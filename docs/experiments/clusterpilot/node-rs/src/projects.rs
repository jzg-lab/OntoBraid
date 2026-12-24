//! Resolve one explicitly registered Git checkout. Never start Git, source
//! configuration, follow gitdir files or use a client-supplied path.
use crate::{invalid, valid_hex};
use rustix::fs::{Mode, OFlags, openat};
use serde::Serialize;
use std::{
    fs::File,
    io::{self, Read},
    path::{Component, Path},
};

#[derive(Debug, Serialize, PartialEq)]
pub(crate) struct Revision {
    pub branch: Option<String>,
    pub commit: String,
}

pub(crate) fn absolute(path: &Path) -> bool {
    path.is_absolute()
        && path
            .components()
            .all(|c| matches!(c, Component::Normal(_) | Component::RootDir))
        && path.parent().is_some()
}

const OPEN: OFlags = OFlags::RDONLY
    .union(OFlags::CLOEXEC)
    .union(OFlags::NONBLOCK)
    .union(OFlags::NOFOLLOW);

fn directory(parent: &File, path: &Path) -> io::Result<File> {
    let mut dir = parent.try_clone()?;
    for part in path.components() {
        let Component::Normal(name) = part else {
            return Err(invalid("unexpected directory component"));
        };
        dir = openat(&dir, name, OPEN | OFlags::DIRECTORY, Mode::empty())?.into();
    }
    Ok(dir)
}

fn read(dir: &File, path: &Path, limit: u64) -> io::Result<String> {
    let parent = directory(dir, path.parent().ok_or_else(|| invalid("missing parent"))?)?;
    let name = path.file_name().ok_or_else(|| invalid("missing name"))?;
    let file: File = openat(parent, name, OPEN, Mode::empty())?.into();
    let m = file.metadata()?;
    if !m.is_file() || m.len() > limit {
        return Err(invalid("unsupported reference file"));
    }
    let mut text = String::new();
    file.take(limit + 1).read_to_string(&mut text)?;
    if text.len() as u64 > limit {
        return Err(invalid("reference file too large"));
    }
    Ok(text)
}

fn hash(s: &str) -> io::Result<String> {
    let s = s.strip_suffix('\n').unwrap_or(s);
    if !(valid_hex(s, 40) || valid_hex(s, 64)) || s.bytes().all(|b| b == b'0') {
        return Err(invalid("invalid commit reference"));
    }
    Ok(s.to_ascii_lowercase())
}

fn name_ok(s: &str) -> bool {
    (1..=240).contains(&s.len())
        && !s.ends_with('.')
        && !s.contains("..")
        && !s.contains("@{")
        && s.split('/')
            .all(|c| !c.is_empty() && !c.starts_with('.') && !c.ends_with(".lock"))
        && !s.chars().any(|c| {
            c.is_control()
                || c.is_whitespace()
                || "~^:?*[\\".contains(c)
                || matches!(c, '\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{2069}')
        })
}

fn resolve(git: &File) -> io::Result<Revision> {
    let head = read(git, Path::new("HEAD"), 512)?;
    let Some(name) = head.strip_prefix("ref: refs/heads/") else {
        return Ok(Revision {
            branch: None,
            commit: hash(&head)?,
        });
    };
    let name = name.strip_suffix('\n').unwrap_or(name);
    if !name_ok(name) {
        return Err(invalid("invalid branch"));
    }
    let target = format!("refs/heads/{name}");
    let commit = match read(git, Path::new(&target), 128) {
        Ok(value) => hash(&value)?,
        Err(e) if e.kind() == io::ErrorKind::NotFound => {
            let packed = read(git, Path::new("packed-refs"), 4 * 1024 * 1024)?;
            let mut rows = packed
                .lines()
                .filter_map(|line| line.split_once(' '))
                .filter(|(_, r)| *r == target);
            let (value, _) = rows
                .next()
                .ok_or_else(|| io::Error::from(io::ErrorKind::NotFound))?;
            if rows.next().is_some() {
                return Err(invalid("ambiguous reference"));
            }
            hash(value)?
        }
        Err(e) => return Err(e),
    };
    Ok(Revision {
        branch: Some(name.to_string()),
        commit,
    })
}

fn load(path: &Path) -> io::Result<Revision> {
    if !absolute(path) {
        return Err(invalid("absolute checkout required"));
    }
    let root = directory(&File::open("/")?, path.strip_prefix("/").unwrap())?;
    let git = directory(&root, Path::new(".git"))?;
    // HEAD and a branch reference are distinct files. Reject a moving sample.
    let rev = resolve(&git)?;
    if resolve(&git)? != rev {
        return Err(io::Error::from(io::ErrorKind::WouldBlock));
    }
    Ok(rev)
}

pub(crate) fn sample(path: &Path) -> Result<Revision, &'static str> {
    load(path).map_err(|e| match e.kind() {
        io::ErrorKind::PermissionDenied => "project_access_denied",
        io::ErrorKind::NotFound => "project_unavailable",
        io::ErrorKind::WouldBlock => "project_changing",
        _ => "project_unsupported",
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{fs, os::unix::fs::symlink};
    struct Repo(std::path::PathBuf);
    impl Drop for Repo {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    #[test]
    fn refs_packed_detached_unsupported_and_missing() {
        let repo = Repo(std::env::temp_dir().canonicalize().unwrap().join(format!(
            "cp-project-{}-{}",
            std::process::id(),
            time::OffsetDateTime::now_utc().unix_timestamp_nanos()
        )));
        let git = repo.0.join(".git");
        fs::create_dir(&repo.0).unwrap();
        fs::create_dir_all(git.join("refs/heads/design")).unwrap();
        let topic = "design/项目";
        let target = git.join("refs/heads").join(topic);
        fs::write(git.join("HEAD"), format!("ref: refs/heads/{topic}\n")).unwrap();
        assert_eq!(sample(&repo.0), Err("project_unavailable"));
        let a = "a".repeat(40);
        let b = "b".repeat(64);
        fs::write(
            git.join("packed-refs"),
            format!("# pack-refs\n{a} refs/heads/{topic}\n"),
        )
        .unwrap();
        assert_eq!(
            sample(&repo.0).unwrap(),
            Revision {
                branch: Some(topic.into()),
                commit: a.clone()
            }
        );
        fs::write(&target, &b).unwrap();
        assert_eq!(sample(&repo.0).unwrap().commit, b);
        fs::remove_file(&target).unwrap();
        symlink(git.join("HEAD"), &target).unwrap();
        assert!(sample(&repo.0).is_err());
        fs::write(git.join("HEAD"), format!("{a}\n")).unwrap();
        assert_eq!(
            sample(&repo.0).unwrap(),
            Revision {
                branch: None,
                commit: a
            }
        );
        for content in [
            "ref: refs/heads/../../outside",
            "ref: refs/tags/a",
            "ref: refs/heads/a\nb",
            "ref: refs/heads/a/.hidden",
            "ref: refs/heads/\u{202e}main",
            "bad",
        ] {
            fs::write(git.join("HEAD"), content).unwrap();
            assert!(sample(&repo.0).is_err());
        }
        symlink(&repo.0, repo.0.join("alias")).unwrap();
        assert!(sample(&repo.0.join("alias")).is_err());
        assert!(!absolute(Path::new("/")));
        assert!(!absolute(Path::new("some-relative-path")));
    }
}
