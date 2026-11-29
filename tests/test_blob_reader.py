"""Regression coverage for binary-safe batched Git blob reads."""

import subprocess

import pytest

from contribution_analytics.blob_reader import BlobReader, text_lines


def test_batch_blob_reader(tmp_path):
    """One process returns exact binary/text bytes and recovers after invalid objects."""
    subprocess.run(["git", "init", str(tmp_path)], check=True, capture_output=True)
    contents = [b"a\r\nb\n", b"\0\xff\n", b""]
    ids = [
        subprocess.check_output(["git", "-C", str(tmp_path), "hash-object", "-w", "--stdin"], input=raw)
        .decode()
        .strip()
        for raw in contents
    ]
    with BlobReader(tmp_path) as reader:
        assert reader.read(ids[0]) == contents[0]
        process = reader.process
        assert reader.read(ids[1]) == contents[1]
        assert reader.read(ids[2]) == contents[2]
        assert reader.process is process
        assert reader.lines(ids[0], "100644") == text_lines(contents[0])
        assert reader.lines(ids[1], "100644") == []
        with pytest.raises(ValueError):
            reader.read("0" * len(ids[0]))
        assert reader.read(ids[0]) == contents[0]
    assert reader.process is None


def test_shared_reader_rejects_replacement_policy(tmp_path, monkeypatch):
    """Repository object replacement prevents sharing raw blobs by immutable hash."""
    from contribution_analytics.blob_reader import shareable_blobs

    subprocess.run(["git", "init", str(tmp_path)], check=True, capture_output=True)
    monkeypatch.delenv("GIT_REPLACE_REF_BASE", raising=False)
    assert shareable_blobs(tmp_path)
    monkeypatch.setenv("GIT_REPLACE_REF_BASE", "refs/custom/")
    assert not shareable_blobs(tmp_path)
