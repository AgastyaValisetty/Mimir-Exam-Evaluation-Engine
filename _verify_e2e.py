import requests
import os
os.chdir("D:/Work/claude_tests/exam_test")

BASE = "http://localhost:5000"

print("=" * 60)
print("COMPLETE END-TO-END VERIFICATION")
print("=" * 60)

# 1. Health
r = requests.get(f"{BASE}/health")
assert r.status_code == 200, f"Health check failed: {r.status_code}"
print(f"\n[1/8] Health check: {r.json()}")

# 2. Login as admin
r = requests.post(f"{BASE}/auth/login", json={"username": "admin", "password": "admin123"})
assert r.status_code == 200, f"Login failed: {r.status_code}"
token = r.json()["token"]
print(f"[2/8] Login as admin: token={token[:20]}... force_reset={r.json()['force_reset']} is_admin={r.json()['is_admin']}")

headers = {"Authorization": f"Bearer {token}"}

# 3. Get profile
r = requests.get(f"{BASE}/auth/me", headers=headers)
assert r.status_code == 200, f"/auth/me failed: {r.status_code}"
print(f"[3/8] Profile: username={r.json()['username']} admin={r.json()['is_admin']}")

# 4. List users (admin only)
r = requests.get(f"{BASE}/auth/admin/users", headers=headers)
assert r.status_code == 200, f"/auth/admin/users failed: {r.status_code}"
users = r.json()["users"]
print(f"[4/8] Users: {len(users)} users found ({', '.join(u['username'] for u in users)})")

# 5. List jobs (empty initially)
r = requests.get(f"{BASE}/jobs", headers=headers)
assert r.status_code == 200, f"/jobs failed: {r.status_code}"
print(f"[5/8] Jobs list: {r.json()['total']} jobs total")

# 6. Upload a file (chunked)
r = requests.post(
    f"{BASE}/upload-chunk/",
    data={"filename": "final_exam.pdf", "exam_id": "CS101-FINAL", "chunk_index": "0", "total_chunks": "1"},
    files={"file": ("final_exam.pdf", b"mock exam content here", "application/pdf")},
    headers=headers,
)
assert r.status_code == 200, f"Upload failed: {r.status_code}"
upload_resp = r.json()
print(f"[6/8] Upload: status={upload_resp['status']} job_id={upload_resp.get('job_id')}")

# 7. List jobs (should have job now)
r = requests.get(f"{BASE}/jobs", headers=headers)
assert r.status_code == 200
jobs = r.json()["jobs"]
print(f"[7/8] Jobs list: {r.json()['total']} jobs total")
if jobs:
    j = jobs[0]
    print(f"     Job #{j['id']}: exam={j['exam_id']} file={j['filename']} status={j['status']}")

# 8. Get job detail
if jobs:
    job_id = jobs[0]["id"]
    r = requests.get(f"{BASE}/jobs/{job_id}", headers=headers)
    assert r.status_code == 200, f"Get job #{job_id} failed: {r.status_code}"
    j = r.json()["job"]
    print(f"[8/8] Job #{j['id']}: exam={j['exam_id']} file={j['filename']} status={j['status']} progress={j['progress']}%")
    print(f"     created_by={j['created_by']} created_at={j['created_at']}")

# Refresh token
r = requests.post(f"{BASE}/auth/refresh", headers=headers)
assert r.status_code == 200, f"Refresh token failed: {r.status_code}"
print(f"\n[+] Token refresh: OK (new token: {r.json()['token'][:20]}...)")

# Login as test_user (force_reset)
r = requests.post(f"{BASE}/auth/login", json={"username": "test_user", "password": "123456"})
assert r.status_code == 200
print(f"[+] Test user login: force_reset={r.json()['force_reset']} (expected: True)")

print("\n" + "=" * 60)
print("ALL VERIFICATIONS PASSED ✅")
print("=" * 60)