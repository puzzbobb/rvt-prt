//! Element record bodies read as object graphs: `rvt_prt.core.objgraph.Decoder.graph` in Rust.
//!
//! The class layouts stay Python's: a `GraphReader` asks its decoder for a class's fields
//! (`plan(tag)`: `[(key, op)]`, compiled from the file's schema) and for its name (`name(tag)`)
//! once each, then reads every body with them, building the same objects the Python reader
//! builds (`Obj` and `Ptr` named tuples, dicts, lists, ints, floats, bools, bytes, str). Whatever
//! does not read as laid out is a ValueError.
use std::collections::HashMap;
use std::sync::OnceLock;

use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyBool, PyBytes, PyDict, PyFloat, PyList, PyString, PyTuple};

/// An array's count past the bytes left (and past this, for elements of no bytes) is not Revit's.
const MANY: u64 = 1 << 16;
/// Inline classes nested deeper than this are taken for a class that contains itself.
const DEPTH: u32 = 200;

#[derive(Clone, Copy)]
enum Scalar {
    Bool,
    U8,
    I16,
    I32,
    U32,
    F32,
    F64,
    I64,
}

impl Scalar {
    fn from_code(code: &str) -> Option<Self> {
        Some(match code {
            "?" => Scalar::Bool,
            "B" => Scalar::U8,
            "h" => Scalar::I16,
            "i" => Scalar::I32,
            "I" => Scalar::U32,
            "f" => Scalar::F32,
            "d" => Scalar::F64,
            "q" => Scalar::I64,
            _ => return None,
        })
    }

    fn size(self) -> usize {
        match self {
            Scalar::Bool | Scalar::U8 => 1,
            Scalar::I16 => 2,
            Scalar::I32 | Scalar::U32 | Scalar::F32 => 4,
            Scalar::F64 | Scalar::I64 => 8,
        }
    }
}

enum Op {
    Scalar(Scalar),
    /// 16 bytes (a GUID)
    Guid,
    /// a fixed run of scalars, as a list
    Fixed(Scalar, usize),
    /// `u32 n` and n scalars, as a list
    Var(Scalar),
    /// `u32 token` and, when non-zero, the class tag of the object it points to
    Ptr,
    /// `u32 token` of an object in another record
    ExtPtr,
    /// an inline object of a class, as a dict
    Class(i32),
    /// `u32 n` and n UTF-16 units
    Text,
    /// a ClassDefinitionRef's `u16` class tag, as {"class_tag": tag}
    ClassDefRef,
    /// an Extensible Storage entity's discriminator and schema GUID
    Entity,
    /// a fixed count (Some) or `u32 n` (None) of elements, as a list
    Array(Option<usize>, Box<Op>),
    /// a layout that cannot be read (a fixed array without a count)
    Bad,
}

struct Plan {
    fields: Vec<(Py<PyString>, Op)>,
}

fn err(msg: impl Into<String>) -> PyErr {
    PyValueError::new_err(msg.into())
}

fn parse_op(op: &Bound<'_, PyAny>) -> PyResult<Op> {
    let t = op.cast::<PyTuple>()?;
    let kind: String = t.get_item(0)?.extract()?;
    let scalar = |i: usize| -> PyResult<Scalar> {
        let code: String = t.get_item(i)?.extract()?;
        Scalar::from_code(&code).ok_or_else(|| err(format!("scalar code {code}")))
    };
    Ok(match kind.as_str() {
        "s" => Op::Scalar(scalar(1)?),
        "g" => Op::Guid,
        "sf" => Op::Fixed(scalar(1)?, t.get_item(2)?.extract()?),
        "sv" => Op::Var(scalar(1)?),
        "p" => Op::Ptr,
        "x" => Op::ExtPtr,
        "c" => Op::Class(t.get_item(1)?.extract()?),
        "t" => Op::Text,
        "cdr" => Op::ClassDefRef,
        "es" => Op::Entity,
        "a" => Op::Array(t.get_item(1)?.extract()?, Box::new(parse_op(&t.get_item(2)?)?)),
        "bad" => Op::Bad,
        _ => return Err(err(format!("field op {kind}"))),
    })
}

/// Class tags are u16; the pointer queue's Extensible Storage entity is -1 (no class).
const TAGS: usize = 1 << 16;

/// The object graphs of one file's record bodies, its class layouts given by `plan` and `name`.
#[pyclass(frozen, module = "rvt_prt._native")]
pub struct GraphReader {
    /// by class tag, each asked of Python once
    plans: Box<[OnceLock<Plan>]>,
    names: Box<[OnceLock<Option<Py<PyString>>>]>,
    plan_fn: Py<PyAny>,
    name_fn: Py<PyAny>,
    ptr_type: Py<PyAny>,
    obj_type: Py<PyAny>,
    /// the named tuples' tp_alloc: each made as tuple.__new__(cls, items) makes it, an instance
    /// of `cls` holding the items, without the calls and copies of going through tuple.__new__
    ptr_alloc: pyo3::ffi::allocfunc,
    obj_alloc: pyo3::ffi::allocfunc,
}

/// An instance of the tuple subclass `cls` (a named tuple, of `alloc` its tp_alloc) holding `items`,
/// as `tuple.__new__(cls, items)` makes it.
fn new_tuple<'py, const N: usize>(py: Python<'py>, alloc: pyo3::ffi::allocfunc, cls: &Bound<'py, PyAny>,
                                  items: [Bound<'py, PyAny>; N]) -> PyResult<Bound<'py, PyAny>> {
    unsafe {
        let made = Bound::from_owned_ptr_or_err(py, alloc(cls.as_ptr().cast(), N as pyo3::ffi::Py_ssize_t))?;
        for (i, item) in items.into_iter().enumerate() {
            // steals the item's reference; a fresh tuple of refcount 1 takes it
            if pyo3::ffi::PyTuple_SetItem(made.as_ptr(), i as pyo3::ffi::Py_ssize_t, item.into_ptr()) != 0 {
                return Err(PyErr::fetch(py));
            }
        }
        Ok(made)
    }
}

fn tp_alloc(cls: &Bound<'_, PyAny>) -> PyResult<pyo3::ffi::allocfunc> {
    let t = cls.cast::<pyo3::types::PyType>()?;
    if !t.is_subclass_of::<PyTuple>()? {
        return Err(err("not a tuple subclass"));
    }
    let slot = unsafe { pyo3::ffi::PyType_GetSlot(t.as_ptr().cast(), pyo3::ffi::Py_tp_alloc) };
    if slot.is_null() {
        return Err(err("no tp_alloc"));
    }
    Ok(unsafe { std::mem::transmute::<*mut std::ffi::c_void, pyo3::ffi::allocfunc>(slot) })
}

struct State<'a, 'py> {
    py: Python<'py>,
    body: &'a [u8],
    /// (token, class tag, offset) of the pointers read, in order
    pending: Vec<(u32, i32, usize)>,
    reader: &'a GraphReader,
    depth: u32,
}

impl<'py> State<'_, 'py> {
    fn bytes(&self, pos: usize, n: usize) -> PyResult<&[u8]> {
        pos.checked_add(n)
            .and_then(|end| self.body.get(pos..end))
            .ok_or_else(|| err(format!("record does not decode (reading {n} bytes at {pos} of {})", self.body.len())))
    }

    fn u16_at(&self, pos: usize) -> PyResult<u16> {
        Ok(u16::from_le_bytes(self.bytes(pos, 2)?.try_into().unwrap()))
    }

    fn u32_at(&self, pos: usize) -> PyResult<u32> {
        Ok(u32::from_le_bytes(self.bytes(pos, 4)?.try_into().unwrap()))
    }

    fn scalar(&self, s: Scalar, pos: usize) -> PyResult<Bound<'py, PyAny>> {
        let py = self.py;
        let b = self.bytes(pos, s.size())?;
        Ok(match s {
            Scalar::Bool => PyBool::new(py, b[0] != 0).to_owned().into_any(),
            Scalar::U8 => b[0].into_pyobject(py)?.into_any(),
            Scalar::I16 => i16::from_le_bytes(b.try_into().unwrap()).into_pyobject(py)?.into_any(),
            Scalar::I32 => i32::from_le_bytes(b.try_into().unwrap()).into_pyobject(py)?.into_any(),
            Scalar::U32 => u32::from_le_bytes(b.try_into().unwrap()).into_pyobject(py)?.into_any(),
            Scalar::F32 => PyFloat::new(py, f32::from_le_bytes(b.try_into().unwrap()) as f64).into_any(),
            Scalar::F64 => PyFloat::new(py, f64::from_le_bytes(b.try_into().unwrap())).into_any(),
            Scalar::I64 => i64::from_le_bytes(b.try_into().unwrap()).into_pyobject(py)?.into_any(),
        })
    }

    fn scalars(&self, s: Scalar, n: usize, pos: &mut usize) -> PyResult<Bound<'py, PyAny>> {
        let size = s.size();
        let total = n.checked_mul(size).ok_or_else(|| err("array count past the record"))?;
        self.bytes(*pos, total)?;
        let mut items = Vec::with_capacity(n);
        for i in 0..n {
            items.push(self.scalar(s, *pos + i * size)?);
        }
        *pos += total;
        Ok(PyList::new(self.py, items)?.into_any())
    }

    /// Bytes `pos..pos + n` as far as the body goes (Python's slice).
    fn slice(&self, pos: usize, n: usize) -> &[u8] {
        let end = pos.saturating_add(n).min(self.body.len());
        self.body.get(pos.min(end)..end).unwrap_or(&[])
    }

    fn ptr(&self, token: u32, tag: Option<u16>, pos: usize) -> PyResult<Bound<'py, PyAny>> {
        let py = self.py;
        let args = [
            token.into_pyobject(py)?.into_any(),
            match tag {
                Some(t) => t.into_pyobject(py)?.into_any(),
                None => py.None().into_bound(py),
            },
            pos.into_pyobject(py)?.into_any(),
        ];
        new_tuple(py, self.reader.ptr_alloc, self.reader.ptr_type.bind(py), args)
    }

    fn read(&mut self, op: &Op, pos: &mut usize) -> PyResult<Bound<'py, PyAny>> {
        let py = self.py;
        Ok(match op {
            Op::Scalar(s) => {
                let v = self.scalar(*s, *pos)?;
                *pos += s.size();
                v
            }
            Op::Guid => {
                let v = PyBytes::new(py, self.slice(*pos, 16)).into_any();
                *pos += 16;
                v
            }
            Op::Fixed(s, n) => self.scalars(*s, *n, pos)?,
            Op::Var(s) => {
                let n = self.u32_at(*pos)? as usize;
                *pos += 4;
                self.scalars(*s, n, pos)?
            }
            Op::Ptr => {
                let token = self.u32_at(*pos)?;
                if token != 0 {
                    let tag = self.u16_at(*pos + 4)?;
                    self.pending.push((token, tag as i32, *pos));
                    let v = self.ptr(token, Some(tag), *pos)?;
                    *pos += 6;
                    v
                } else {
                    let v = self.ptr(0, None, *pos)?;
                    *pos += 4;
                    v
                }
            }
            Op::ExtPtr => {
                let v = self.ptr(self.u32_at(*pos)?, None, *pos)?;
                *pos += 4;
                v
            }
            Op::Class(tag) => self.class(*tag, pos)?.into_any(),
            Op::Text => {
                let n = self.u32_at(*pos)? as usize;
                let raw = self.slice(*pos + 4, n.saturating_mul(2));
                if !raw.len().is_multiple_of(2) {
                    return Err(err("record does not decode (truncated UTF-16)"));
                }
                let units: Vec<u16> = raw.chunks_exact(2).map(|c| u16::from_le_bytes([c[0], c[1]])).collect();
                let s = String::from_utf16(&units).map_err(|_| err("record does not decode (UTF-16)"))?;
                *pos = *pos + 4 + 2 * n;
                PyString::new(py, &s).into_any()
            }
            Op::ClassDefRef => {
                let d = PyDict::new(py);
                d.set_item(pyo3::intern!(py, "class_tag"), self.u16_at(*pos)?)?;
                *pos += 2;
                d.into_any()
            }
            Op::Entity => {
                let disc = self.u32_at(*pos)? as i32;
                let d = PyDict::new(py);
                d.set_item(pyo3::intern!(py, "discriminator"), disc)?;
                if disc != -1 {
                    *pos += 4;
                } else {
                    d.set_item(pyo3::intern!(py, "schema_guid"), PyBytes::new(py, self.slice(*pos + 4, 16)))?;
                    self.pending.push((0xFFFF_FFFF, -1, *pos));
                    *pos += 20;
                }
                d.into_any()
            }
            Op::Array(count, item) => {
                let n = match count {
                    Some(n) => *n,
                    None => {
                        let n = self.u32_at(*pos)? as u64;
                        *pos += 4;
                        if n > MANY && n > (self.body.len() as u64).saturating_sub(*pos as u64) {
                            return Err(err(format!("array of {n} in {} bytes", self.body.len().saturating_sub(*pos))));
                        }
                        n as usize
                    }
                };
                let mut items = Vec::with_capacity(n.min(1 << 16));
                for _ in 0..n {
                    items.push(self.read(item, pos)?);
                }
                PyList::new(py, items)?.into_any()
            }
            Op::Bad => return Err(err("record does not decode (a fixed array without a count)")),
        })
    }

    /// Past a field as `read` reads it, making nothing: the same bytes, failing where it fails.
    fn skip(&mut self, op: &Op, pos: &mut usize) -> PyResult<()> {
        match op {
            Op::Scalar(s) => {
                self.bytes(*pos, s.size())?;
                *pos += s.size();
            }
            Op::Guid => *pos += 16,
            Op::Fixed(s, n) => self.skip_scalars(*s, *n, pos)?,
            Op::Var(s) => {
                let n = self.u32_at(*pos)? as usize;
                *pos += 4;
                self.skip_scalars(*s, n, pos)?
            }
            Op::Ptr => {
                *pos += if self.u32_at(*pos)? != 0 { self.u16_at(*pos + 4)?; 6 } else { 4 };
            }
            Op::ExtPtr => {
                self.u32_at(*pos)?;
                *pos += 4;
            }
            Op::Class(tag) => self.skip_class(*tag, pos)?,
            Op::Text => {
                let n = self.u32_at(*pos)? as usize;
                let raw = self.slice(*pos + 4, n.saturating_mul(2));
                if !raw.len().is_multiple_of(2) {
                    return Err(err("record does not decode (truncated UTF-16)"));
                }
                let units = raw.chunks_exact(2).map(|c| u16::from_le_bytes([c[0], c[1]]));
                if char::decode_utf16(units).any(|c| c.is_err()) {
                    return Err(err("record does not decode (UTF-16)"));
                }
                *pos = *pos + 4 + 2 * n;
            }
            Op::ClassDefRef => {
                self.u16_at(*pos)?;
                *pos += 2;
            }
            Op::Entity => {
                *pos += if self.u32_at(*pos)? as i32 != -1 { 4 } else { 20 };
            }
            Op::Array(count, item) => {
                let n = match count {
                    Some(n) => *n,
                    None => {
                        let n = self.u32_at(*pos)? as u64;
                        *pos += 4;
                        if n > MANY && n > (self.body.len() as u64).saturating_sub(*pos as u64) {
                            return Err(err(format!("array of {n} in {} bytes", self.body.len().saturating_sub(*pos))));
                        }
                        n as usize
                    }
                };
                match item.as_ref() {
                    Op::Scalar(s) => self.skip_scalars(*s, n, pos)?,
                    item => {
                        for _ in 0..n {
                            self.skip(item, pos)?;
                        }
                    }
                }
            }
            Op::Bad => return Err(err("record does not decode (a fixed array without a count)")),
        }
        Ok(())
    }

    fn skip_scalars(&self, s: Scalar, n: usize, pos: &mut usize) -> PyResult<()> {
        let total = n.checked_mul(s.size()).ok_or_else(|| err("array count past the record"))?;
        self.bytes(*pos, total)?;
        *pos += total;
        Ok(())
    }

    fn skip_class(&mut self, tag: i32, pos: &mut usize) -> PyResult<()> {
        if self.depth >= DEPTH {
            return Err(err("record does not decode (inline classes nested too deep)"));
        }
        let reader = self.reader;
        let plan = reader.plan(self.py, tag)?;
        self.depth += 1;
        for (_key, op) in &plan.fields {
            self.skip(op, pos)?;
        }
        self.depth -= 1;
        Ok(())
    }

    fn class(&mut self, tag: i32, pos: &mut usize) -> PyResult<Bound<'py, PyDict>> {
        if self.depth >= DEPTH {
            return Err(err("record does not decode (inline classes nested too deep)"));
        }
        let reader = self.reader;
        let plan = reader.plan(self.py, tag)?;
        self.depth += 1;
        let out = PyDict::new(self.py);
        for (key, op) in &plan.fields {
            let v = self.read(op, pos)?;
            out.set_item(key.bind(self.py), v)?;
        }
        self.depth -= 1;
        Ok(out)
    }
}

impl GraphReader {
    fn plan(&self, py: Python<'_>, tag: i32) -> PyResult<&Plan> {
        let slot = usize::try_from(tag).ok().and_then(|t| self.plans.get(t)).ok_or_else(|| err(format!("class tag {tag}")))?;
        if let Some(p) = slot.get() {
            return Ok(p);
        }
        // a class that fails to compile is asked again each time, failing each time, as in Python
        let given = self.plan_fn.bind(py).call1((tag,))?;
        let mut fields = Vec::new();
        for item in given.try_iter()? {
            let item = item?;
            let pair = item.cast::<PyTuple>()?;
            let key = pair.get_item(0)?.cast_into::<PyString>()?;
            let key = PyString::intern(py, key.to_str()?).unbind();
            fields.push((key, parse_op(&pair.get_item(1)?)?));
        }
        let _ = slot.set(Plan { fields });  // or another thread's, the same
        Ok(slot.get().unwrap())
    }

    fn name(&self, py: Python<'_>, tag: i32) -> PyResult<Option<Py<PyString>>> {
        let Some(slot) = usize::try_from(tag).ok().and_then(|t| self.names.get(t)) else {
            return Ok(None);  // the ES entity: no class
        };
        if let Some(n) = slot.get() {
            return Ok(n.as_ref().map(|s| s.clone_ref(py)));
        }
        let given = self.name_fn.bind(py).call1((tag,))?;
        let name = if given.is_none() { None } else { Some(given.cast_into::<PyString>()?.unbind()) };
        let _ = slot.set(name);
        Ok(slot.get().unwrap().as_ref().map(|s| s.clone_ref(py)))
    }
}

#[pymethods]
impl GraphReader {
    /// `plan(tag)`: [(key, op)] of a class's fields; `name(tag)`: its name, or None where the
    /// catalog lacks it; `ptr_type`, `obj_type`: the Ptr and Obj named tuples.
    #[new]
    fn new(py: Python<'_>, plan: Py<PyAny>, name: Py<PyAny>, ptr_type: Py<PyAny>, obj_type: Py<PyAny>) -> PyResult<Self> {
        let (ptr_alloc, obj_alloc) = (tp_alloc(ptr_type.bind(py))?, tp_alloc(obj_type.bind(py))?);
        Ok(GraphReader {
            plans: (0..TAGS).map(|_| OnceLock::new()).collect(),
            names: (0..TAGS).map(|_| OnceLock::new()).collect(),
            plan_fn: plan,
            name_fn: name,
            ptr_type,
            obj_type,
            ptr_alloc,
            obj_alloc,
        })
    }

    /// The fields of a record body's root object alone, its pointers unread, as objgraph.root
    /// reads them (a dict; a ValueError where it does not read as laid out).
    fn root<'py>(&self, py: Python<'py>, body: &[u8]) -> PyResult<Bound<'py, PyDict>> {
        let mut st = State { py, body, pending: Vec::new(), reader: self, depth: 0 };
        let tag = st.u16_at(0)? as i32;
        let mut pos = 2usize;
        st.class(tag, &mut pos)
    }

    /// For each body, a tuple of its root object's fields `keys` (None for one its class lacks),
    /// the others passed over unmade; None for a body whose root does not read as laid out, where
    /// `root` fails. objgraph.root_fields.
    fn root_fields<'py>(&self, py: Python<'py>, bodies: &Bound<'py, PyList>, keys: Vec<String>) -> PyResult<Bound<'py, PyList>> {
        let wanted: Vec<Bound<'py, PyString>> = keys.iter().map(|k| PyString::intern(py, k)).collect();
        let out = PyList::empty(py);
        for item in bodies.iter() {
            let body = item.cast::<PyBytes>()?.as_bytes();
            let mut st = State { py, body, pending: Vec::new(), reader: self, depth: 0 };
            let mut got: Vec<Option<Bound<'py, PyAny>>> = vec![None; wanted.len()];
            let read = (|| -> PyResult<()> {
                let tag = st.u16_at(0)? as i32;
                let plan = self.plan(py, tag)?;
                let mut pos = 2usize;
                st.depth = 1;
                for (key, op) in &plan.fields {
                    match wanted.iter().position(|w| w.is(key.bind(py))) {
                        Some(i) => got[i] = Some(st.read(op, &mut pos)?),
                        None => st.skip(op, &mut pos)?,
                    }
                }
                Ok(())
            })();
            if read.is_err() {
                out.append(py.None())?;
                continue;
            }
            let values: Vec<Bound<'py, PyAny>> = got.into_iter().map(|v| v.unwrap_or_else(|| py.None().into_bound(py))).collect();
            out.append(PyTuple::new(py, values)?)?;
        }
        Ok(out)
    }

    /// (objects, edges, partial) of a record body, as objgraph.Decoder._graph reads it.
    fn graph<'py>(&self, py: Python<'py>, body: &[u8]) -> PyResult<(Bound<'py, PyList>, Bound<'py, PyDict>, bool)> {
        let mut st = State { py, body, pending: Vec::new(), reader: self, depth: 0 };
        let mut queue: Vec<(u32, i32)> = vec![(0, st.u16_at(0)? as i32)];
        let (mut pos, mut qi, mut partial) = (2usize, 0usize, false);
        let objects = PyList::empty(py);
        let edges = PyDict::new(py);
        let mut shared: HashMap<u32, usize> = HashMap::new();
        let obj_type = self.obj_type.bind(py);
        while qi < queue.len() {
            let (token, tag) = queue[qi];
            qi += 1;
            let Some(name) = self.name(py, tag)? else {
                // an Extensible Storage entity, or a class the catalog lacks: its length is
                // unknown, so what follows it is not read
                partial = true;
                break;
            };
            let start = st.pending.len();
            let fields = st.class(tag, &mut pos)?;
            let src = objects.len();
            let obj = [
                tag.into_pyobject(py)?.into_any(),
                name.into_bound(py).into_any(),
                token.into_pyobject(py)?.into_any(),
                fields.into_any(),
            ];
            objects.append(new_tuple(py, self.obj_alloc, obj_type, obj)?)?;
            for &(ptoken, ptag, offset) in &st.pending[start..] {
                let index = match shared.get(&ptoken) {
                    Some(&i) => i,
                    None => {
                        let i = queue.len();
                        queue.push((ptoken, ptag));
                        if ptoken != 0xFFFF_FFFF {
                            shared.insert(ptoken, i);
                        }
                        i
                    }
                };
                edges.set_item((src, offset), index)?;
            }
        }
        if pos != body.len() && !partial {
            return Err(err(format!("graph leaves {} bytes", body.len() as i64 - pos as i64)));
        }
        Ok((objects, edges, partial))
    }
}
