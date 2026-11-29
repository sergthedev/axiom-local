//! File grants: the only way a path ever reaches the Python service.
//!
//! A path is granted when the person picks it in a native dialog or drops it on the window. The web
//! view only ever holds an opaque grant id; it can neither invent a path nor read one back.

use std::collections::VecDeque;
use std::path::{Path, PathBuf};
use std::sync::Mutex;

const MAX_GRANTS: usize = 64;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum GrantKind {
    Open,
    Save,
}

struct Grant {
    id: String,
    kind: GrantKind,
    path: PathBuf,
}

#[derive(Default)]
pub struct Grants {
    items: Mutex<VecDeque<Grant>>,
    counter: Mutex<u64>,
}

impl Grants {
    pub fn insert(&self, kind: GrantKind, path: PathBuf) -> String {
        let mut counter = self.counter.lock().unwrap();
        *counter += 1;
        let id = format!("g{}-{:08x}", *counter, rand_suffix(*counter));
        drop(counter);
        let mut items = self.items.lock().unwrap();
        items.push_back(Grant { id: id.clone(), kind, path });
        while items.len() > MAX_GRANTS {
            items.pop_front();
        }
        id
    }

    pub fn resolve(&self, id: &str, kind: GrantKind) -> Option<PathBuf> {
        let items = self.items.lock().unwrap();
        items.iter().find(|g| g.id == id && g.kind == kind).map(|g| g.path.clone())
    }
}

/// Unpredictable-enough suffix so a grant id cannot be guessed from the counter. Not a secret.
fn rand_suffix(counter: u64) -> u32 {
    use std::time::{SystemTime, UNIX_EPOCH};
    let nanos = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.subsec_nanos()).unwrap_or(0);
    let mixed = (nanos as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15) ^ counter.wrapping_mul(0xC2B2_AE3D);
    (mixed >> 16) as u32
}

pub fn display_name(path: &Path) -> String {
    path.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default()
}

pub fn is_csv_like(path: &Path) -> bool {
    matches!(
        path.extension().map(|e| e.to_string_lossy().to_ascii_lowercase()).as_deref(),
        Some("csv") | Some("txt")
    )
}
