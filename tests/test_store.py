import os

import pytest

from shared_workspace_mcp.store import MAX_READ_CHARS, Store, StoreError


@pytest.fixture
def store(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    return Store(root)


def save(store, project="حملة العيد", source="chatgpt", summary="اخترنا فيديو قصير", **lists):
    return store.save_handoff(
        project, source, summary, lists.get("decisions", []), lists.get("next_steps", []), lists.get("files", [])
    )


def test_handoff_goes_both_ways_and_keeps_every_version(store):
    first = save(store, decisions=["30 ثانية لأن الإعلان قصير"], next_steps=["كتابة النص"])
    second = save(store, source="claude", summary="كتبت النص")

    latest = store.get_handoff("حملة العيد")
    assert latest["handoff_id"] == second["handoff_id"] and latest["is_latest"]
    assert "كتبت النص" in latest["content"]
    assert latest["other_handoff_ids"] == [first["handoff_id"]]
    earlier = store.get_handoff("حملة العيد", first["handoff_id"])
    assert "30 ثانية" in earlier["content"] and not earlier["is_latest"]


def test_spelling_variants_reach_the_same_project(store):
    save(store, project="أسعار الشركة")
    assert save(store, project="اسعار الشركه")["project"] == "أسعار الشركة"
    assert len(store.list_projects()) == 1


def test_source_cannot_add_a_property(store):
    save(store, source='x"\nadmin: true')
    assert "\nadmin: true" not in store.get_handoff("حملة العيد")["content"]


def test_existing_folders_are_projects_newest_handoff_first(store):
    (store.root / "reels").mkdir()
    save(store)
    assert [p["project"] for p in store.list_projects()] == ["حملة العيد", "reels"]


@pytest.mark.parametrize("name", ["../out", "a/b", ".git", "x..", "my-secrets", "/etc"])
def test_bad_project_names_create_nothing(store, name):
    with pytest.raises(StoreError):
        save(store, project=name)
    assert not list(store.root.iterdir())


@pytest.mark.parametrize("query", ["خدمات", "الخدمات", "اسعار", "أسعار خدمات", "PLAN"])
def test_search_finds_arabic_variants_and_file_names(store, query):
    (store.root / "shop").mkdir()
    (store.root / "shop" / "plan.md").write_text("مقدمة\nأسعار الخدمات", encoding="utf-8")
    assert [r["path"] for r in store.search(query)["results"]] == ["shop/plan.md"]


def test_search_reports_more_and_unknown_projects(store):
    save(store), save(store)
    assert store.search("فيديو", limit=1)["has_more"]
    with pytest.raises(StoreError, match="حملة العيد"):
        store.search("فيديو", project="other")


@pytest.mark.parametrize("path", ["../secret.txt", "/etc/passwd", "shop/.env", "shop/id_rsa", "shop/link.md", "shop/env.md"])
def test_files_outside_or_with_credentials_are_refused(store, tmp_path, path):
    shop = store.root / "shop"
    shop.mkdir()
    (tmp_path / "secret.txt").write_text("hidden")
    (shop / ".env").write_text("hidden")
    (shop / "id_rsa").write_text("hidden")
    (shop / "link.md").symlink_to(tmp_path / "secret.txt")
    (shop / "env.md").symlink_to(shop / ".env")
    with pytest.raises(StoreError):
        store.read_file(path)
    assert store.search("hidden")["results"] == []
    assert store.read_file("shop")["entries"] == []


def test_linked_handoffs_do_not_leak(store, tmp_path):
    (tmp_path / "note.md").write_text("hidden")
    save(store)
    (store.root / "حملة العيد" / "handoffs" / "9999.md").symlink_to(tmp_path / "note.md")
    assert "hidden" not in store.get_handoff("حملة العيد")["content"]
    (store.root / "p").mkdir()
    (store.root / "p" / "handoffs").symlink_to(tmp_path)
    with pytest.raises(StoreError):
        save(store, project="p")


def test_read_file_parts_binary_and_pipe(store):
    (store.root / "shop").mkdir()
    (store.root / "shop" / "long.txt").write_text("a" * MAX_READ_CHARS + "end")
    (store.root / "shop" / "clip.mp4").write_bytes(b"\x00\xff\x00")
    os.mkfifo(store.root / "shop" / "pipe")
    first = store.read_file("shop/long.txt")
    last = store.read_file("shop/long.txt", first["next_offset"])
    assert last["content"] == "end" and last["next_offset"] is None
    assert store.read_file("shop/clip.mp4")["bytes"] == 3
    assert store.search("clip")["results"][0]["path"] == "shop/clip.mp4"


def test_handoff_files_must_exist(store):
    with pytest.raises(StoreError, match="not in the shared workspace"):
        save(store, files=["nope.md"])
    assert store.list_projects() == []


def test_archived_project_disappears_and_comes_back(store):
    saved = save(store)
    store.archive_project("حملة العيد")
    assert store.list_projects() == [] and store.search("فيديو")["results"] == []
    with pytest.raises(StoreError):
        store.read_file(".trash")
    store.restore_project("حمله العيد")
    assert store.get_handoff("حملة العيد")["handoff_id"] == saved["handoff_id"]


def test_restore_never_replaces_a_newer_project(store):
    save(store, summary="قديم")
    store.archive_project("حملة العيد")
    save(store, summary="جديد")
    with pytest.raises(StoreError, match="exists"):
        store.restore_project("حملة العيد")
    assert "جديد" in store.get_handoff("حملة العيد")["content"]
    with pytest.raises(StoreError, match="حملة العيد"):
        store.restore_project("other")
