"""Validate report cache reuse, deleted output recovery and byte-preserving refresh."""

from contribution_analytics.export_cache import export_group


def test_report_group_cache(tmp_path):
    """Only an intact matching group skips calculation; identical bytes retain their mtime."""
    output, manifest = tmp_path / "exports", tmp_path / "manifest.json"
    calls = []

    def produce(folder):
        """Write two report artifacts to the isolated staging directory."""
        calls.append(folder)
        paths = [folder / name for name in ("a.csv", "b.csv")]
        for path in paths:
            path.write_text("same", encoding="utf-8")
        return paths

    opts = {"reuse": True, "progress": lambda _: None}
    paths = export_group(output, manifest, "v1", produce, **opts)
    stamp = paths[0].stat().st_mtime_ns
    assert export_group(output, manifest, "v1", produce, **opts) == paths
    assert len(calls) == 1
    paths[1].unlink()
    export_group(output, manifest, "v1", produce, **opts)
    assert len(calls) == 2 and paths[1].is_file()
    export_group(output, manifest, "v2", produce, **opts)
    assert len(calls) == 3 and paths[0].stat().st_mtime_ns == stamp
