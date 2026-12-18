"""Cache builds turn the cyclic collector off for the process, on again once none is building,
whichever thread ends first (core/diskcache._uncollected)."""
import gc
import threading

from rvt_prt.core import diskcache


def test_a_build_ending_on_another_thread_leaves_collection_off_for_one_still_building():
    assert gc.isenabled()
    started, finish = threading.Event(), threading.Event()
    seen = []
    # another thread's build starts first and ends while this thread's is under way
    other = threading.Thread(target=diskcache._uncollected, args=(lambda: (started.set(), finish.wait(5)),))
    other.start()
    started.wait(5)

    def mine():
        finish.set()
        other.join(5)
        seen.append(gc.isenabled())
    diskcache._uncollected(mine)
    assert seen == [False]
    assert gc.isenabled()


def test_nested_builds_turn_collection_on_after_the_outermost():
    seen = []
    diskcache._uncollected(lambda: seen.append((diskcache._uncollected(gc.isenabled), gc.isenabled())))
    assert seen == [(False, False)] and gc.isenabled()
