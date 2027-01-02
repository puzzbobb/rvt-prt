//! How wide a TrueType font's own instructions make its glyphs at a whole-pixel size, as Windows'
//! GDI measures text (model/gdi.py): skrifa's interpreter, in black and white.
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use skrifa::instance::{LocationRef, Size};
use skrifa::outline::{DrawSettings, Engine, HintingInstance, HintingOptions, Target, pen::NullPen};
use skrifa::{FontRef, GlyphId, MetadataProvider};

/// The advance in pixels of each of `glyphs` of the font file `data` at `px` pixels an em, as its
/// instructions leave it; None of a glyph that has none or cannot be run.
#[pyfunction]
pub fn hinted_advances(data: &[u8], px: u32, glyphs: Vec<u32>) -> PyResult<Vec<Option<f32>>> {
    let bad = |e: String| PyValueError::new_err(e);
    let font = FontRef::new(data).map_err(|e| bad(e.to_string()))?;
    let outlines = font.outline_glyphs();
    let options = HintingOptions { engine: Engine::Interpreter, target: Target::Mono };
    let hinting = HintingInstance::new(&outlines, Size::new(px as f32), LocationRef::default(), options)
        .map_err(|e| bad(e.to_string()))?;
    if !hinting.is_enabled() {
        return Ok(vec![None; glyphs.len()]);
    }
    Ok(glyphs
        .into_iter()
        .map(|g| {
            let glyph = outlines.get(GlyphId::new(g))?;
            let drawn = glyph.draw(DrawSettings::hinted(&hinting, false), &mut NullPen).ok()?;
            drawn.advance_width
        })
        .collect())
}
