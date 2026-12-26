#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)


# Direct script execution also needs the repository root on sys.path.
from server.mypm.app import create_app  # noqa: E402
from server.mypm.config import Config  # noqa: E402


class SmokeTestAPI(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix='pilotdeck-smoke-')
        db_file = os.path.join(self._tmp.name, 'pm.db')

        cfg = Config()
        cfg.PILOTDECK_MODE = "self_hosted"
        cfg.DB_FILE = db_file
        env = patch.dict(os.environ, PM_AGENT_TOKEN="smoke-supervisor", PM_TASK_WORKER_TOKEN="")
        env.start()
        self.addCleanup(env.stop)
        self.app = create_app(cfg)
        self.client = self.app.test_client()
        self.client.environ_base["HTTP_X_PM_AGENT_TOKEN"] = "smoke-supervisor"

    def tearDown(self):
        self._tmp.cleanup()

    def _create_project(self):
        resp = self.client.post('/api/projects', json={'name': 'Smoke Project'})
        self.assertEqual(resp.status_code, 201, resp.get_data(as_text=True))
        body = resp.get_json()
        self.assertTrue(body.get('success'), body)
        return body['data']

    def test_patch_concurrency(self):
        proj = self._create_project()
        pid = proj['id']

        resp_get = self.client.get(f'/api/projects/{pid}')
        self.assertEqual(resp_get.status_code, 200, resp_get.get_data(as_text=True))
        cur = resp_get.get_json()['data']

        resp_conflict = self.client.patch(
            f'/api/projects/{pid}',
            json={'ifUpdatedAt': 'not-a-timestamp', 'status': 'in-progress'},
        )
        self.assertEqual(resp_conflict.status_code, 409, resp_conflict.get_data(as_text=True))

        resp_ok = self.client.patch(
            f'/api/projects/{pid}',
            json={'ifUpdatedAt': cur['updatedAt'], 'status': 'in-progress'},
        )
        self.assertEqual(resp_ok.status_code, 200, resp_ok.get_data(as_text=True))
        patched = resp_ok.get_json()['data']
        self.assertEqual(patched['status'], 'in-progress')
        self.assertNotEqual(patched['updatedAt'], cur['updatedAt'])

    def test_agent_actions_happy_path_and_idempotency(self):
        proj = self._create_project()
        pid = proj['id']

        resp_get = self.client.get(f'/api/projects/{pid}')
        self.assertEqual(resp_get.status_code, 200, resp_get.get_data(as_text=True))
        cur = resp_get.get_json()['data']

        payload = {
            'agentId': 'smoke',
            'actions': [
                {
                    'id': 'act-smoke-001',
                    'projectId': pid,
                    'type': 'set_progress',
                    'params': {'progress': 10},
                    'ifUpdatedAt': cur['updatedAt'],
                }
            ],
        }

        resp = self.client.post('/api/agent/actions', json=payload)
        self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True))
        body = resp.get_json()
        self.assertTrue(body.get('success'), body)
        self.assertTrue(body['data']['changed'], body)
        self.assertTrue(body['data'].get('lastUpdated'), body)

        r0 = body['data']['results'][0]
        self.assertTrue(r0.get('success'), r0)
        self.assertEqual(r0.get('projectId'), pid)
        self.assertEqual(int(r0['project'].get('progress') or 0), 10)
        self.assertEqual(r0['event']['id'], 'act-smoke-001')

        # Idempotency: same action id returns existing event and current project.
        resp2 = self.client.post('/api/agent/actions', json=payload)
        self.assertEqual(resp2.status_code, 200, resp2.get_data(as_text=True))
        body2 = resp2.get_json()
        self.assertTrue(body2.get('success'), body2)
        r0b = body2['data']['results'][0]
        self.assertTrue(r0b.get('success'), r0b)
        self.assertEqual(r0b.get('message'), 'action exists')

    def test_agent_actions_record_only_and_partial_success(self):
        project = self._create_project()
        project_id = project["id"]
        actions = [
            {"type": "set_status", "params": {"status": "paused"}, "recordOnly": True},
            {"type": "set_priority", "params": {"priority": "high"}},
            {"type": "set_progress", "params": {"progress": 110}},
            {"type": "bump_progress", "params": {"delta": -120}},
            {"type": "add_tag", "params": {"tag": " docs "}},
            {"type": "add_tag", "params": {"tag": "docs"}},
            {"type": "remove_tag", "params": {"tag": "docs"}},
            {"type": "append_note", "params": {"note": " logged "}},
            {"type": "append_note", "params": {"note": "saved", "alsoWriteToProjectNotes": True}},
            {"type": "set_progress", "params": {"progress": "invalid"}},
            {"type": "bump_progress", "params": {"delta": "bad"}},
            {"type": "add_tag", "params": {}},
            {"type": "set_status", "params": {"status": "unknown"}},
            {"type": "set_priority", "params": {"priority": "unknown"}},
            {"type": "append_note", "params": {}},
            {"type": "unknown"},
            {"type": "set_status", "ifUpdatedAt": "stale"},
            {"type": "set_status", "projectId": "missing"},
        ]
        response = self.client.post("/api/agent/actions", json={
            "projectId": project_id, "agentId": "editor", "actions": actions,
        })
        self.assertEqual(response.status_code, 200)
        results = response.json["data"]["results"]
        self.assertEqual([r["status"] for r in results], [200] * 10 + [400] * 6 + [409, 404])
        self.assertEqual([r["changed"] for r in results[:10]],
                         [False, True, True, True, True, False, True, False, True, False])
        self.assertEqual(results[0]["event"]["data"]["after"]["status"], "paused")
        self.assertEqual(results[0]["project"]["status"], project["status"])
        self.assertEqual(results[2]["project"]["progress"], 100)
        self.assertEqual(results[3]["event"]["message"], "bump progress -120 -> 0%")
        self.assertEqual(results[4]["event"]["data"]["before"]["tags"], [])
        self.assertEqual(results[4]["event"]["data"]["after"]["tags"], ["docs"])
        self.assertEqual(results[6]["project"]["tags"], [])
        self.assertEqual(results[7]["event"]["message"], "logged")
        self.assertTrue(results[8]["project"]["notes"].endswith("(editor) saved"))
        self.assertEqual([r["error"] for r in results[10:16]], [
            "delta must be an integer", "tag is required", "invalid status: unknown",
            "invalid priority: unknown", "note is required", "unknown action type: unknown",
        ])

    def test_project_batch_savepoints_and_patch_compatibility(self):
        project = self._create_project()
        project_id = project["id"]
        ops = [
            {"id": project_id, "opId": "missing", "patch": None},
            {"id": "missing", "patch": {}},
            {"id": project_id, "ifUpdatedAt": "stale", "patch": {"progress": 42}},
            {"id": project_id, "ifUpdatedAt": project["updatedAt"], "patch": {
                "id": "other", "createdAt": "other", "ifUpdatedAt": "nested",
                "status": "paused", "category": "docs", "priority": "urgent",
                "progress": 12, "budget": 45, "actualCost": 17,
            }},
        ]
        response = self.client.post("/api/projects/batch", json={"ops": ops})
        self.assertEqual(response.status_code, 200)
        results = response.json["data"]["results"]
        self.assertEqual([r["status"] for r in results], [400, 404, 409, 200])
        saved = self.client.get(f"/api/projects/{project_id}").json["data"]
        self.assertEqual(saved, results[-1]["data"])
        self.assertEqual(saved["createdAt"], project["createdAt"])
        self.assertEqual(saved["id"], project_id)
        self.assertEqual(saved["ifUpdatedAt"], "nested")
        self.assertEqual((saved["budget"], saved["actualCost"]), (45, 17))
        updated = self.client.patch(f"/api/projects/{project_id}", json={
            "ifUpdatedAt": saved["updatedAt"], "progress": 20, "id": "other",
        }).json["data"]
        self.assertEqual(updated["ifUpdatedAt"], "nested")
        self.assertEqual(updated["progress"], 20)

    def test_agent_profiles_and_token_usage_stats(self):
        # Agent profile CRUD-lite
        resp_create = self.client.post('/api/agent/profiles', json={
            'name': 'Desktop Planner',
            'role': 'planner',
            'skills': ['pilotdeck-skill'],
            'writebackPolicy': 'minimal',
        })
        self.assertEqual(resp_create.status_code, 201, resp_create.get_data(as_text=True))
        body_create = resp_create.get_json()
        self.assertTrue(body_create.get('success'), body_create)
        profile = body_create['data']
        pid = profile['id']

        resp_patch = self.client.patch(f'/api/agent/profiles/{pid}', json={'enabled': False})
        self.assertEqual(resp_patch.status_code, 200, resp_patch.get_data(as_text=True))
        patched = resp_patch.get_json()['data']
        self.assertFalse(bool(patched.get('enabled')))

        resp_list = self.client.get('/api/agent/profiles')
        self.assertEqual(resp_list.status_code, 200, resp_list.get_data(as_text=True))
        listed = resp_list.get_json()['data']
        self.assertTrue(any(str(x.get('id')) == pid for x in listed), listed)

        # Token usage ingest and aggregation
        usage_payload = {
            'records': [
                {
                    'id': 'usage-smoke-001',
                    'projectId': 'proj-smoke',
                    'agentId': 'desktop-agent',
                    'workspace': 'E:/work/repo-a',
                    'source': 'opencode',
                    'model': 'gpt-5.3-codex',
                    'promptTokens': 100,
                    'completionTokens': 40,
                    'totalTokens': 140,
                    'cost': 0.12,
                    'ts': '2026-02-06T10:00:00',
                },
                {
                    'id': 'usage-smoke-002',
                    'projectId': 'proj-smoke',
                    'agentId': 'desktop-agent',
                    'workspace': 'E:/work/repo-a',
                    'source': 'opencode',
                    'model': 'gpt-5.3-codex',
                    'promptTokens': 60,
                    'completionTokens': 20,
                    'totalTokens': 80,
                    'cost': 0.05,
                    'ts': '2026-02-06T11:00:00',
                },
            ]
        }
        resp_usage = self.client.post('/api/agent/usage', json=usage_payload)
        self.assertEqual(resp_usage.status_code, 200, resp_usage.get_data(as_text=True))
        body_usage = resp_usage.get_json()
        self.assertTrue(body_usage.get('success'), body_usage)
        self.assertEqual(int(body_usage['data'].get('created') or 0), 2, body_usage)

        resp_tokens = self.client.get('/api/stats/tokens?projectId=proj-smoke')
        self.assertEqual(resp_tokens.status_code, 200, resp_tokens.get_data(as_text=True))
        token_data = resp_tokens.get_json()['data']
        totals = token_data['totals']
        self.assertEqual(int(totals.get('records') or 0), 2)
        self.assertEqual(int(totals.get('totalTokens') or 0), 220)


if __name__ == '__main__':
    unittest.main(verbosity=2)
