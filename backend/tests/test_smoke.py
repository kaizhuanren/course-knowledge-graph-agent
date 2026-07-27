import base64
import asyncio
import os
import time
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite:///./data/test_app.db"

from fastapi.testclient import TestClient

from app.main import app
from app.core.security import hash_password
from app.db.models import User
from app.db.session import SessionLocal
from app.services.task_service import request_task_cancellation, running_tasks


def test_course_document_build_smoke():
    db_path = Path("data/test_app.db")
    if db_path.exists():
        db_path.unlink()

    with TestClient(app) as client:
        register = client.post(
            "/api/auth/register",
            json={"username": "teacher_smoke", "password": "secret123"},
        )
        assert register.status_code == 200

        login = client.post("/api/auth/login", json={"username": "teacher_smoke", "password": "secret123"})
        assert login.status_code == 200
        headers = {"Authorization": "Bearer {}".format(login.json()["access_token"])}

        course = client.post(
            "/api/courses",
            json={"course_code": "DS", "course_name": "数据结构", "subject": "计算机"},
            headers=headers,
        )
        assert course.status_code == 200
        course_id = course.json()["id"]

        content = "第 1 章 树和二叉树\n二叉树是树结构。二叉搜索树是二叉树的一种。AVL树是一种自平衡二叉搜索树。"
        upload = client.post(
            "/api/courses/{}/documents/upload".format(course_id),
            files={"file": ("ds.txt", content.encode("utf-8"), "text/plain")},
            headers=headers,
        )
        assert upload.status_code == 200
        document_id = upload.json()["id"]

        parsed = client.post("/api/documents/{}/parse".format(document_id), headers=headers)
        assert parsed.status_code == 200
        assert parsed.json()["chunk_count"] >= 1

        task = client.post("/api/agent/kg-build", json={"course_id": course_id, "document_ids": [document_id]}, headers=headers)
        assert task.status_code == 200
        task_id = task.json()["id"]

        status = None
        for _ in range(30):
            time.sleep(0.1)
            current = client.get("/api/agent/kg-build/{}".format(task_id), headers=headers)
            status = current.json()["status"]
            if status in {"waiting_review", "failed"}:
                break
        assert status == "waiting_review"

        approved = client.post(
            "/api/courses/{}/graph/versions/{}/approve".format(course_id, current.json()["version_id"]),
            headers=headers,
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "waiting_review"
        listed_course = next(item for item in client.get("/api/courses", headers=headers).json() if item["id"] == course_id)
        assert listed_course["workflow_status"] == "waiting_review"
        assert listed_course["review_version_id"] == current.json()["version_id"]

        graph = client.get("/api/courses/{}/graph".format(course_id), headers=headers)
        assert graph.status_code == 200
        assert len(graph.json()["nodes"]) >= 1


def test_public_registration_cannot_create_admin():
    db_path = Path("data/test_app.db")
    if db_path.exists():
        db_path.unlink()

    with TestClient(app) as client:
        admin_register = client.post(
            "/api/auth/register",
            json={"username": "admin_attempt", "password": "secret123", "role": "admin"},
        )
        assert admin_register.status_code == 422

        teacher_register = client.post(
            "/api/auth/register",
            json={"username": "teacher_only", "password": "secret123"},
        )
        assert teacher_register.status_code == 200
        assert teacher_register.json()["role"] == "teacher"


def test_admin_user_agent_and_dashboard_management():
    db_path = Path("data/test_app.db")
    if db_path.exists():
        db_path.unlink()

    with TestClient(app) as client:
        db = SessionLocal()
        db.add(User(username="admin_test", password_hash=hash_password("admin-secret-123"), role="admin", full_name="测试管理员"))
        db.commit()
        db.close()

        login = client.post("/api/auth/login", json={"username": "admin_test", "password": "admin-secret-123"})
        assert login.status_code == 200
        headers = {"Authorization": "Bearer {}".format(login.json()["access_token"])}

        created = client.post(
            "/api/users",
            json={
                "username": "managed_teacher",
                "password": "teacher-secret-123",
                "full_name": "受管教师",
                "role": "teacher",
                "is_active": True,
            },
            headers=headers,
        )
        assert created.status_code == 200
        user_id = created.json()["id"]
        assert client.get("/api/users", headers=headers).status_code == 200

        updated = client.put("/api/users/{}".format(user_id), json={"role": "student"}, headers=headers)
        assert updated.status_code == 200
        assert updated.json()["role"] == "student"
        assert client.post("/api/users/{}/deactivate".format(user_id), headers=headers).status_code == 200
        assert client.post("/api/users/{}/activate".format(user_id), headers=headers).status_code == 200
        assert client.post(
            "/api/users/{}/reset-password".format(user_id),
            json={"new_password": "teacher-new-secret"},
            headers=headers,
        ).status_code == 200
        assert client.post("/api/users/{}/deactivate".format(login.json()["user"]["id"]), headers=headers).status_code == 409

        introduction = client.get("/api/agents/introduction", headers=headers)
        assert introduction.status_code == 200
        assert introduction.json()["is_default"] is True

        agents = client.get("/api/agent-configs", headers=headers)
        assert agents.status_code == 200
        assert {item["agent_type"] for item in agents.json()} == {"build", "chat", "governance"}
        governance = next(item for item in agents.json() if item["agent_type"] == "governance")
        agent = client.put(
            "/api/agent-configs/{}".format(governance["id"]),
            json={
                "system_prompt": "测试治理 Prompt",
                "prompt_template": "课程：{{course}}，请求：{{request}}",
            },
            headers=headers,
        )
        assert agent.status_code == 200
        assert agent.json()["description"] == governance["description"]
        forbidden_metadata_update = client.put(
            "/api/agent-configs/{}".format(governance["id"]),
            json={
                "system_prompt": "测试",
                "prompt_template": "测试",
                "name": "不允许修改的名称",
            },
            headers=headers,
        )
        assert forbidden_metadata_update.status_code == 422
        assert client.get("/api/dashboard", headers=headers).status_code == 200


def test_evidence_quality_version_and_merge_flow():
    db_path = Path("data/test_app.db")
    if db_path.exists():
        db_path.unlink()

    with TestClient(app) as client:
        client.post("/api/auth/register", json={"username": "teacher_graph", "password": "secret123"})
        login = client.post("/api/auth/login", json={"username": "teacher_graph", "password": "secret123"})
        headers = {"Authorization": "Bearer {}".format(login.json()["access_token"])}
        course = client.post(
            "/api/courses",
            json={"course_code": "KG", "course_name": "知识图谱测试"},
            headers=headers,
        ).json()
        upload = client.post(
            "/api/courses/{}/documents/upload".format(course["id"]),
            files={"file": ("kg.txt", "第一章 图\n图是由顶点和边组成的数据结构。路径是图中的概念。".encode(), "text/plain")},
            headers=headers,
        ).json()
        client.post("/api/documents/{}/parse".format(upload["id"]), headers=headers)
        task = client.post(
            "/api/agent/kg-build",
            json={"course_id": course["id"], "document_ids": [upload["id"]]},
            headers=headers,
        ).json()
        for _ in range(40):
            current = client.get("/api/agent/kg-build/{}".format(task["id"]), headers=headers).json()
            if current["status"] in {"waiting_review", "failed"}:
                break
            time.sleep(0.05)
        assert current["status"] == "waiting_review"

        events = client.get("/api/agent/kg-build/{}/events".format(task["id"]), headers=headers).json()
        assert events
        first_payload = __import__("json").loads(events[0]["payload_json"])
        assert first_payload["event_type"] == events[0]["event_type"]
        assert first_payload["id"] == events[0]["id"]

        stream = client.get(
            "/api/agent/kg-build/{}/stream".format(task["id"]),
            params={"token": login.json()["access_token"], "last_event_id": events[0]["id"]},
        )
        assert stream.status_code == 200
        assert "event: message" in stream.text
        assert "id: {}".format(events[0]["id"]) not in stream.text

        points = client.get(
            "/api/courses/{}/knowledge-points".format(course["id"]),
            params={"version_id": current["version_id"]},
            headers=headers,
        ).json()
        assert points
        evidence = client.get(
            "/api/knowledge-points/{}/evidence".format(points[0]["id"]), headers=headers
        )
        assert evidence.status_code == 200
        assert evidence.json()[0]["quote"]

        quality = client.get(
            "/api/courses/{}/graph/quality-report".format(course["id"]),
            params={"version_id": current["version_id"]},
            headers=headers,
        ).json()
        assert "report" in quality and "issues" in quality

        manual_a = client.post(
            "/api/courses/{}/knowledge-points".format(course["id"]),
            json={"version_id": current["version_id"], "name": "二叉搜索树"},
            headers=headers,
        ).json()
        manual_b = client.post(
            "/api/courses/{}/knowledge-points".format(course["id"]),
            json={"version_id": current["version_id"], "name": "二叉搜索树概念"},
            headers=headers,
        ).json()
        candidates = client.get(
            "/api/courses/{}/knowledge-points/duplicates".format(course["id"]),
            params={"version_id": current["version_id"]},
            headers=headers,
        ).json()
        assert any({item["left"]["id"], item["right"]["id"]} == {manual_a["id"], manual_b["id"]} for item in candidates)
        merged = client.post(
            "/api/knowledge-points/merge",
            json={"master_id": manual_a["id"], "duplicate_ids": [manual_b["id"]]},
            headers=headers,
        )
        assert merged.status_code == 200
        client.delete("/api/knowledge-points/{}".format(manual_a["id"]), headers=headers)

        client.post("/api/knowledge-points/{}/approve".format(points[0]["id"]), headers=headers)
        published = client.post(
            "/api/courses/{}/graph/publish".format(course["id"]),
            params={"version_id": current["version_id"]},
            headers=headers,
        )
        assert published.status_code == 200

        other_course = client.post(
            "/api/courses",
            json={"course_code": "OTHER", "course_name": "另一课程"},
            headers=headers,
        ).json()
        leaked = client.get(
            "/api/courses/{}/graph/versions/{}".format(other_course["id"], current["version_id"]),
            headers=headers,
        )
        assert leaked.status_code == 404


def test_image_document_creates_structured_asset():
    db_path = Path("data/test_app.db")
    if db_path.exists():
        db_path.unlink()

    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    )
    with TestClient(app) as client:
        client.post("/api/auth/register", json={"username": "teacher_image", "password": "secret123"})
        login = client.post("/api/auth/login", json={"username": "teacher_image", "password": "secret123"})
        headers = {"Authorization": "Bearer {}".format(login.json()["access_token"])}
        course = client.post(
            "/api/courses",
            json={"course_code": "IMG", "course_name": "图片课程"},
            headers=headers,
        ).json()
        document = client.post(
            "/api/courses/{}/documents/upload".format(course["id"]),
            files={"file": ("figure.png", png, "image/png")},
            headers=headers,
        ).json()
        parsed = client.post("/api/documents/{}/parse".format(document["id"]), headers=headers)
        assert parsed.status_code == 200
        assert parsed.json()["document"]["parse_status"] == "parsed"
        elements = client.get("/api/documents/{}/elements".format(document["id"]), headers=headers).json()
        assets = client.get("/api/documents/{}/assets".format(document["id"]), headers=headers).json()
        assert len(elements) == 1
        assert len(assets) == 1
        assert elements[0]["asset_id"] == assets[0]["id"]
        content = client.get("/api/document-assets/{}/content".format(assets[0]["id"]), headers=headers)
        assert content.status_code == 200
        assert content.content == png


def test_running_task_can_be_actually_cancelled():
    async def scenario():
        task_id = 987654
        running = asyncio.create_task(asyncio.sleep(30))
        running_tasks[task_id] = running
        request_task_cancellation(task_id)
        try:
            await running
        except asyncio.CancelledError:
            pass
        finally:
            running_tasks.pop(task_id, None)
        assert running.cancelled()

    asyncio.run(scenario())
