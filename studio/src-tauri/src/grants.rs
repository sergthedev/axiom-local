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
    /// A folder the person picked (an AX-01 model pack to install).
    Dir,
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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_grant_resolves_only_for_its_own_kind_and_id() {
        let grants = Grants::default();
        let open = grants.insert(GrantKind::Open, PathBuf::from("/data/a.csv"));
        let save = grants.insert(GrantKind::Save, PathBuf::from("/out/r.json"));
        assert_eq!(grants.resolve(&open, GrantKind::Open), Some(PathBuf::from("/data/a.csv")));
        assert_eq!(grants.resolve(&open, GrantKind::Save), None);
        assert_eq!(grants.resolve(&save, GrantKind::Open), None);
        assert_eq!(grants.resolve("g1-00000000", GrantKind::Open), None);
        assert_eq!(grants.resolve("/data/a.csv", GrantKind::Open), None);
    }

    #[test]
    fn grant_ids_are_distinct_and_the_table_is_bounded() {
        let grants = Grants::default();
        let first = grants.insert(GrantKind::Open, PathBuf::from("/x/0.csv"));
        let mut ids = std::collections::HashSet::new();
        for i in 0..(MAX_GRANTS + 10) {
            assert!(ids.insert(grants.insert(GrantKind::Open, PathBuf::from(format!("/x/{i}.csv")))));
        }
        assert_eq!(grants.resolve(&first, GrantKind::Open), None, "the oldest grant was evicted");
    }

    #[test]
    fn only_csv_like_files_are_accepted_for_drops() {
        assert!(is_csv_like(Path::new("/a/b.CSV")));
        assert!(is_csv_like(Path::new("b.txt")));
        assert!(!is_csv_like(Path::new("b.xlsx")));
        assert!(!is_csv_like(Path::new("b")));
        assert_eq!(display_name(Path::new("/secret/dir/b.csv")), "b.csv");
    }
}
