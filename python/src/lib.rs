//! `midibridge._core`: midi-bridge-core for the Python app.
use midi_bridge_core as core;
use pyo3::prelude::*;
use pyo3::types::PyBytes;

/// Settings for a processed route (the fields of `midibridge.model.Processing`).
fn settings(p: &Bound<'_, PyAny>) -> PyResult<core::Processing> {
    let g = |k: &str| p.getattr(k);
    Ok(core::Processing {
        in_channel: g("in_channel")?.extract()?,
        out_channel: g("out_channel")?.extract()?,
        transpose: g("transpose")?.extract()?,
        velocity_scale: g("velocity_scale")?.extract()?,
        fixed_velocity: g("fixed_velocity")?.extract()?,
        pass_notes: g("pass_notes")?.extract()?,
        pass_cc: g("pass_cc")?.extract()?,
        pass_pitchbend: g("pass_pitchbend")?.extract()?,
        pass_program: g("pass_program")?.extract()?,
        pass_aftertouch: g("pass_aftertouch")?.extract()?,
        pass_clock: g("pass_clock")?.extract()?,
        pass_sysex: g("pass_sysex")?.extract()?,
    })
}

/// One route's processor. `process(midi_bytes, processing)` returns the bytes
/// to send, or None to drop the message.
#[pyclass]
struct Processor {
    inner: core::Processor,
}

#[pymethods]
impl Processor {
    #[new]
    fn new() -> Self {
        Self { inner: core::Processor::new() }
    }

    fn process<'py>(&mut self, py: Python<'py>, msg: &[u8], processing: &Bound<'py, PyAny>) -> PyResult<Option<Bound<'py, PyBytes>>> {
        let p = settings(processing)?;
        Ok(self.inner.process(msg, &p).map(|b| PyBytes::new(py, &b)))
    }

    fn clear(&mut self) {
        self.inner.clear();
    }

    #[getter]
    fn held_count(&self) -> usize {
        self.inner.held_count()
    }
}

#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<Processor>()?;
    m.add("__version__", env!("CARGO_PKG_VERSION"))?;
    Ok(())
}
