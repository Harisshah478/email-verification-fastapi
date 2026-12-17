import time


def wait_for(client, job_id, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        job = client.get(f"/jobs/{job_id}").json()
        if job["status"] in ("completed", "failed"):
            return job
        time.sleep(0.2)
    raise AssertionError("job did not finish")


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_verify_single_and_fetch(client):
    r = client.post("/emails/verify", json={"email": "Single.User@gmail.com"})
    assert r.status_code == 200
    assert r.json()["status"] == "valid"
    assert client.get("/emails/single.user@gmail.com").json()["status"] == "valid"


def test_bulk_json_dedupes(client):
    r = client.post("/emails/bulk", json={"emails": ["a1@gmail.com", "A1@gmail.com", "bad", "x@yopmail.com"]})
    assert r.status_code == 202
    job = wait_for(client, r.json()["id"])
    assert job["status"] == "completed"
    assert job["total"] == 3 and job["duplicates"] == 1


def test_upload_10k_csv(client):
    lines = ["email"] + [f"user{i}@gmail.com" for i in range(10_000)]
    data = "\n".join(lines).encode()
    start = time.time()
    r = client.post("/emails/upload", files={"file": ("emails.csv", data, "text/csv")})
    assert r.status_code == 202
    job = wait_for(client, r.json()["id"], timeout=120)
    assert job["status"] == "completed"
    assert job["processed"] == 10_000
    assert time.time() - start < 60

    stats = client.get(f"/emails/stats?job_id={job['id']}").json()
    assert stats["by_status"]["valid"] == 10_000

    page = client.get(f"/emails?job_id={job['id']}&page=2&size=100").json()
    assert page["total"] == 10_000 and len(page["items"]) == 100


def test_upload_rejects_wrong_type(client):
    r = client.post("/emails/upload", files={"file": ("x.pdf", b"a@b.com", "application/pdf")})
    assert r.status_code == 400


def test_export_and_delete(client):
    r = client.get("/emails/export?status=invalid")
    assert r.status_code == 200 and r.text.startswith("email,status")
    eid = client.get("/emails/single.user@gmail.com").json()["id"]
    assert client.delete(f"/emails/{eid}").status_code == 204
    assert client.get("/emails/single.user@gmail.com").status_code == 404
