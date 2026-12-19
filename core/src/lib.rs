//! MIDI Bridge's core: what a route is, and what a "processed" route does to
//! each MIDI message. It works on raw MIDI bytes, with no ALSA, CoreMIDI or UI
//! code, so the Linux app, Ouroboros Studio's MIDI page and any Mac or iOS
//! version share one implementation. Routes read and write the app's
//! `routes.json` format.

use serde::{Deserialize, Serialize};
use std::collections::HashMap;

/// A port by name, so routes survive reboots and re-plugging.
#[derive(Clone, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct PortRef {
    pub client: String,
    pub port: String,
}

impl PortRef {
    pub fn key(&self) -> String {
        format!("{}::{}", self.client, self.port)
    }
    pub fn label(&self) -> String {
        if self.port.starts_with(&self.client) {
            self.port.clone()
        } else {
            format!("{} – {}", self.client, self.port)
        }
    }
}

fn yes() -> bool {
    true
}
fn hundred() -> i32 {
    100
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Processing {
    /// 0 = any, 1-16 = only this channel.
    #[serde(default)]
    pub in_channel: u8,
    /// 0 = keep, 1-16 = force this channel.
    #[serde(default)]
    pub out_channel: u8,
    /// Semitones, -48..48.
    #[serde(default)]
    pub transpose: i32,
    /// Percent, 10..200.
    #[serde(default = "hundred")]
    pub velocity_scale: i32,
    /// 0 = off, 1-127 = every note-on uses this.
    #[serde(default)]
    pub fixed_velocity: u8,
    #[serde(default = "yes")]
    pub pass_notes: bool,
    #[serde(default = "yes")]
    pub pass_cc: bool,
    #[serde(default = "yes")]
    pub pass_pitchbend: bool,
    #[serde(default = "yes")]
    pub pass_program: bool,
    #[serde(default = "yes")]
    pub pass_aftertouch: bool,
    /// Clock, start, stop, continue, song position/select, MTC quarter frames.
    #[serde(default = "yes")]
    pub pass_clock: bool,
    #[serde(default = "yes")]
    pub pass_sysex: bool,
}

impl Default for Processing {
    fn default() -> Self {
        serde_json::from_str("{}").unwrap()
    }
}

impl Processing {
    pub fn is_default(&self) -> bool {
        *self == Processing::default()
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, Default)]
#[serde(rename_all = "lowercase")]
pub enum Mode {
    /// Kernel/OS routing, no added latency.
    #[default]
    Direct,
    /// Through the processor.
    Processed,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Route {
    pub source: PortRef,
    pub dest: PortRef,
    #[serde(default)]
    pub mode: Mode,
    #[serde(default = "yes")]
    pub enabled: bool,
    #[serde(default)]
    pub processing: Processing,
    #[serde(default)]
    pub id: String,
}

/// The kind of a MIDI message, from its status byte.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    NoteOff,
    NoteOn,
    PolyPressure,
    Control,
    Program,
    ChannelPressure,
    PitchBend,
    SysEx,
    /// Clock, start, stop, continue, song position/select, quarter frame, tick.
    Clock,
    Other,
}

pub fn kind(status: u8) -> Kind {
    match status & 0xF0 {
        0x80 => Kind::NoteOff,
        0x90 => Kind::NoteOn,
        0xA0 => Kind::PolyPressure,
        0xB0 => Kind::Control,
        0xC0 => Kind::Program,
        0xD0 => Kind::ChannelPressure,
        0xE0 => Kind::PitchBend,
        _ => match status {
            0xF0 => Kind::SysEx,
            0xF1 | 0xF2 | 0xF3 | 0xF8 | 0xF9 | 0xFA | 0xFB | 0xFC => Kind::Clock,
            _ => Kind::Other,
        },
    }
}

pub fn passes_filter(k: Kind, p: &Processing) -> bool {
    match k {
        Kind::NoteOn | Kind::NoteOff => p.pass_notes,
        Kind::Control => p.pass_cc,
        Kind::PitchBend => p.pass_pitchbend,
        Kind::Program => p.pass_program,
        Kind::PolyPressure | Kind::ChannelPressure => p.pass_aftertouch,
        Kind::Clock => p.pass_clock,
        Kind::SysEx => p.pass_sysex,
        Kind::Other => true,
    }
}

/// Processes one route's messages. Remembers which notes are held so a
/// note-off always matches its note-on, even if the settings changed while the
/// key was down.
#[derive(Default, Debug, Clone)]
pub struct Processor {
    /// (in channel, in note) -> (out channel, out note)
    held: HashMap<(u8, u8), (u8, u8)>,
}

impl Processor {
    pub fn new() -> Self {
        // room for every note on a keyboard at once, so the table never grows mid-performance
        Self { held: HashMap::with_capacity(256) }
    }

    /// Forget held notes (after "panic").
    pub fn clear(&mut self) {
        self.held.clear();
    }

    pub fn held_count(&self) -> usize {
        self.held.len()
    }

    /// One complete MIDI message in, the message to send out (or None to drop it).
    pub fn process(&mut self, msg: &[u8], p: &Processing) -> Option<Vec<u8>> {
        let mut out = msg.to_vec();
        self.process_in_place(&mut out, p).then_some(out)
    }

    /// The same, changing the message where it is (processing never changes a
    /// message's length). Returns false to drop it. Doesn't allocate once the
    /// held-note table has grown to the notes held at once, so a real-time
    /// audio thread can call it.
    pub fn process_in_place(&mut self, out: &mut [u8], p: &Processing) -> bool {
        let Some(&status) = out.first() else { return false };
        let k = kind(status);
        let channel_msg = status < 0xF0;
        let ch = status & 0x0F;
        if channel_msg && p.in_channel != 0 && ch != p.in_channel - 1 {
            return false;
        }
        if !passes_filter(k, p) {
            return false;
        }
        if channel_msg && p.out_channel != 0 {
            out[0] = (status & 0xF0) | ((p.out_channel - 1) & 0x0F);
        }
        let out_ch = out[0] & 0x0F;
        match k {
            Kind::NoteOn | Kind::NoteOff if out.len() >= 3 => {
                let note = out[1];
                let vel = out[2];
                let is_off = k == Kind::NoteOff || vel == 0;
                if is_off {
                    if let Some((mc, mn)) = self.held.remove(&(ch, note)) {
                        out[0] = (out[0] & 0xF0) | mc;
                        out[1] = mn;
                        return true;
                    }
                    // an unknown note-off: transpose it anyway, best effort
                }
                let n = note as i32 + p.transpose;
                if !(0..=127).contains(&n) {
                    return false;
                }
                out[1] = n as u8;
                if !is_off {
                    let v = if p.fixed_velocity != 0 {
                        p.fixed_velocity as i32
                    } else {
                        // Python's round(): halves go to the even number
                        round_half_even(vel as f64 * p.velocity_scale as f64 / 100.0)
                    };
                    out[2] = v.clamp(1, 127) as u8;
                    self.held.insert((ch, note), (out_ch, out[1]));
                }
                true
            }
            Kind::PolyPressure if out.len() >= 3 => {
                let n = out[1] as i32 + p.transpose;
                if !(0..=127).contains(&n) {
                    return false;
                }
                out[1] = n as u8;
                true
            }
            _ => true,
        }
    }
}

fn round_half_even(x: f64) -> i32 {
    let r = x.round();
    if (x - x.trunc()).abs() == 0.5 && (r as i64) % 2 != 0 {
        (r - x.signum()) as i32
    } else {
        r as i32
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn default_passes_everything_unchanged() {
        let mut pr = Processor::new();
        assert_eq!(pr.process(&[0x92, 60, 90], &Processing::default()), Some(vec![0x92, 60, 90]));
    }

    #[test]
    fn channel_filter_and_remap() {
        let p = Processing { in_channel: 1, out_channel: 10, ..Default::default() };
        let mut pr = Processor::new();
        assert_eq!(pr.process(&[0x93, 60, 100], &p), None);
        assert_eq!(pr.process(&[0xB0, 7, 100], &p), Some(vec![0xB9, 7, 100]));
    }

    #[test]
    fn transpose_and_matching_note_off_after_settings_change() {
        let mut pr = Processor::new();
        let on = pr.process(&[0x90, 60, 100], &Processing { transpose: 12, ..Default::default() }).unwrap();
        assert_eq!(on[1], 72);
        let off = pr.process(&[0x80, 60, 0], &Processing { transpose: -5, ..Default::default() }).unwrap();
        assert_eq!(off[1], 72);
        assert_eq!(pr.held_count(), 0);
    }

    #[test]
    fn note_on_zero_velocity_is_note_off() {
        let mut pr = Processor::new();
        let p = Processing { transpose: 2, ..Default::default() };
        pr.process(&[0x90, 60, 80], &p);
        assert_eq!(pr.process(&[0x90, 60, 0], &p), Some(vec![0x90, 62, 0]));
        assert_eq!(pr.held_count(), 0);
    }

    #[test]
    fn velocity_scale_fixed_and_out_of_range() {
        let mut pr = Processor::new();
        let p = Processing { velocity_scale: 50, ..Default::default() };
        assert_eq!(pr.process(&[0x90, 60, 101], &p).unwrap()[2], 50); // 50.5 rounds to even
        let p = Processing { fixed_velocity: 127, ..Default::default() };
        assert_eq!(pr.process(&[0x90, 61, 3], &p).unwrap()[2], 127);
        let p = Processing { transpose: 48, ..Default::default() };
        assert_eq!(pr.process(&[0x90, 100, 3], &p), None);
    }

    #[test]
    fn message_filters() {
        let mut pr = Processor::new();
        let p = Processing { pass_clock: false, pass_sysex: false, pass_cc: false, ..Default::default() };
        assert_eq!(pr.process(&[0xF8], &p), None);
        assert_eq!(pr.process(&[0xF0, 0x41, 0xF7], &p), None);
        assert_eq!(pr.process(&[0xB0, 1, 2], &p), None);
        assert!(pr.process(&[0xE0, 0, 64], &p).is_some());
    }

    #[test]
    fn in_place_matches_process() {
        let p = Processing { transpose: 7, out_channel: 3, velocity_scale: 80, pass_cc: false, ..Default::default() };
        let mut a = Processor::new();
        let mut b = Processor::new();
        for m in [[0x90u8, 60, 100], [0xB0, 1, 2], [0x80, 60, 0], [0x95, 120, 50], [0xA0, 10, 3]] {
            let mut buf = m;
            let keep = b.process_in_place(&mut buf, &p);
            assert_eq!(a.process(&m, &p), keep.then(|| buf.to_vec()), "{m:?}");
        }
    }

    #[test]
    fn reads_the_apps_routes_json() {
        let j = r#"{"source":{"client":"MPD218","port":"MPD218 MIDI 1"},"dest":{"client":"Surge XT","port":"in"},"mode":"processed","enabled":true,"processing":{"transpose":-12,"pass_clock":false},"id":"ab12cd34"}"#;
        let r: Route = serde_json::from_str(j).unwrap();
        assert_eq!(r.mode, Mode::Processed);
        assert_eq!(r.processing.transpose, -12);
        assert!(!r.processing.pass_clock && r.processing.pass_notes);
        assert_eq!(r.processing.velocity_scale, 100);
        assert_eq!(r.source.label(), "MPD218 MIDI 1");
    }
}
