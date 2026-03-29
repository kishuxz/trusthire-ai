import httpx
import asyncio
import os
import json
from dotenv import load_dotenv

load_dotenv('/Users/kishorekumar/Portfolio/claude_hackathon/trusthire-backend/.env')

BASE = 'http://127.0.0.1:8000'
SEEKER_EMAIL = 'user@example.com'
SEEKER_PASSWORD = 'string'
RECRUITER_EMAIL = 'recruiter@company.com'
RECRUITER_PASSWORD = 'test123456'
DEMO_JOB_ID = 'b8885cea-065d-47b1-bd3a-2d3ef89cb1ba'

results = []

def log(name, passed, reason=''):
    status = '✅ PASS' if passed else '❌ FAIL'
    msg = f'{status} — {name}'
    if not passed and reason:
        msg += f'\n         Reason: {reason}'
    print(msg)
    results.append((name, passed))


async def test_health(client):
    r = await client.get(f'{BASE}/health')
    log('Health check', r.status_code == 200, f'Got {r.status_code}')


async def test_seeker_login(client):
    r = await client.post(f'{BASE}/api/auth/login',
        json={'email': SEEKER_EMAIL, 'password': SEEKER_PASSWORD})
    ok = r.status_code == 200
    data = r.json() if ok else {}
    has_token = 'token' in data
    has_role = data.get('role') == 'seeker'
    log('Seeker login', ok and has_token and has_role,
        f'status={r.status_code} token={has_token} role={data.get("role")}')
    return data.get('token'), data.get('user_id')


async def test_recruiter_login(client):
    r = await client.post(f'{BASE}/api/auth/login',
        json={'email': RECRUITER_EMAIL, 'password': RECRUITER_PASSWORD})
    ok = r.status_code == 200
    data = r.json() if ok else {}
    has_token = 'token' in data
    has_role = data.get('role') == 'recruiter'
    log('Recruiter login', ok and has_token and has_role,
        f'status={r.status_code} token={has_token} role={data.get("role")}')
    return data.get('token'), data.get('user_id')


async def test_auth_required(client):
    r = await client.get(f'{BASE}/api/profile')
    log('Auth required on /api/profile', r.status_code in [401, 403],
        f'Got {r.status_code} — should be 401 or 403')


async def test_signup(client):
    import uuid
    test_email = f'test_{uuid.uuid4().hex[:8]}@test.dev'
    r = await client.post(f'{BASE}/api/auth/signup', json={
        'email': test_email,
        'password': 'testpass123',
        'role': 'seeker',
        'name': 'Test User'
    })
    ok = r.status_code == 200
    data = r.json() if ok else {}
    has_token = 'token' in data
    log('Signup new seeker', ok and has_token,
        f'status={r.status_code} data={data}')


async def test_get_profile(client, seeker_token):
    r = await client.get(f'{BASE}/api/profile',
        headers={'Authorization': f'Bearer {seeker_token}'})
    ok = r.status_code == 200
    data = r.json() if ok else {}
    has_github = 'github_url' in data or 'github_connected' in data
    has_chunks = 'profile_chunks' in data
    log('Seeker get profile', ok and has_github,
        f'status={r.status_code} fields={list(data.keys())[:8]}')
    log('Profile includes project chunks', ok and has_chunks,
        f'profile_chunks present: {has_chunks}')
    return data


async def test_profile_stats(client, seeker_token):
    r = await client.get(f'{BASE}/api/profile/stats',
        headers={'Authorization': f'Bearer {seeker_token}'})
    ok = r.status_code == 200
    data = r.json() if ok else {}
    log('Seeker profile stats', ok,
        f'status={r.status_code} data={data}')


async def test_profile_status(client, seeker_token):
    r = await client.get(f'{BASE}/api/profile/status',
        headers={'Authorization': f'Bearer {seeker_token}'})
    ok = r.status_code == 200
    log('Seeker profile status', ok, f'status={r.status_code}')


async def test_open_to_work(client, seeker_token):
    r = await client.patch(f'{BASE}/api/profile/open-to-work',
        headers={'Authorization': f'Bearer {seeker_token}'},
        json={'open_to_work': True})
    ok = r.status_code == 200
    log('Open to work toggle', ok, f'status={r.status_code} body={r.text[:100]}')


async def test_sync_trigger(client, seeker_token):
    r = await client.post(f'{BASE}/api/sync/trigger',
        headers={'Authorization': f'Bearer {seeker_token}'})
    ok = r.status_code == 200
    data = r.json() if ok else {}
    has_job_id = 'job_id' in data
    log('Sync trigger', ok and has_job_id,
        f'status={r.status_code} job_id={data.get("job_id")}')
    return data.get('job_id')


async def test_sync_status(client, seeker_token, sync_job_id):
    if not sync_job_id:
        log('Sync status', False, 'No job_id from trigger')
        return
    r = await client.get(f'{BASE}/api/sync/status/{sync_job_id}',
        headers={'Authorization': f'Bearer {seeker_token}'})
    ok = r.status_code == 200
    data = r.json() if ok else {}
    has_status = 'status' in data
    has_progress = 'progress_percent' in data
    log('Sync status endpoint', ok and has_status,
        f'status={r.status_code} sync_status={data.get("status")} progress={data.get("progress_percent")}')


async def test_seeker_matches(client, seeker_token):
    r = await client.get(f'{BASE}/api/matches',
        headers={'Authorization': f'Bearer {seeker_token}'})
    ok = r.status_code == 200
    data = r.json() if ok else []
    is_list = isinstance(data, list)
    log('Seeker get matches', ok and is_list,
        f'status={r.status_code} count={len(data) if is_list else "not a list"}')

    if is_list and len(data) > 0:
        first = data[0]
        has_score = 'final_score' in first
        has_brief_url = 'candidate_brief_url' in first
        log('Match has final_score', has_score, f'keys={list(first.keys())[:10]}')
        log('Match has candidate_brief_url', has_brief_url,
            f'url={first.get("candidate_brief_url")}')
    return data


async def test_recent_matches(client, seeker_token):
    r = await client.get(f'{BASE}/api/matches/recent',
        headers={'Authorization': f'Bearer {seeker_token}'})
    ok = r.status_code == 200
    data = r.json() if ok else []
    log('Seeker recent matches', ok,
        f'status={r.status_code} count={len(data) if isinstance(data, list) else "?"}')


async def test_list_jobs(client, recruiter_token):
    r = await client.get(f'{BASE}/api/jobs',
        headers={'Authorization': f'Bearer {recruiter_token}'})
    ok = r.status_code == 200
    data = r.json() if ok else []
    is_list = isinstance(data, list)
    log('Recruiter list jobs', ok and is_list,
        f'status={r.status_code} count={len(data) if is_list else "?"}')
    return data


async def test_job_status(client, recruiter_token):
    r = await client.get(f'{BASE}/api/jobs/{DEMO_JOB_ID}/status',
        headers={'Authorization': f'Bearer {recruiter_token}'})
    ok = r.status_code == 200
    data = r.json() if ok else {}
    is_complete = data.get('match_status') == 'complete'
    log('Demo job status is complete', ok and is_complete,
        f'match_status={data.get("match_status")} candidates={data.get("candidates_found")}')


async def test_job_matches_with_names(client, recruiter_token):
    r = await client.get(f'{BASE}/api/jobs/{DEMO_JOB_ID}/matches',
        headers={'Authorization': f'Bearer {recruiter_token}'})
    ok = r.status_code == 200
    data = r.json() if ok else []
    candidates = data if isinstance(data, list) else data.get('matches', [])

    log('Job matches returns results', ok and len(candidates) > 0,
        f'status={r.status_code} count={len(candidates)}')

    if candidates:
        first = candidates[0]
        has_name = bool(first.get('candidate_name'))
        has_score = 'final_score' in first
        has_evidence = 'skill_evidence' in first
        has_brief_url = 'recruiter_brief_url' in first
        name = first.get('candidate_name', 'MISSING')

        log('Candidate has name (not user_id)', has_name and name != 'MISSING',
            f'candidate_name={name}')
        log('Candidate has final_score', has_score,
            f'score={first.get("final_score")} band={first.get("band")}')
        log('Candidate has skill_evidence', has_evidence,
            f'evidence count={len(first.get("skill_evidence", []))}')
        log('Candidate has recruiter_brief_url', has_brief_url,
            f'url={first.get("recruiter_brief_url")}')

        print('\n  Top candidates:')
        for c in candidates[:5]:
            print(f'    {c.get("candidate_name", "?")} | {c.get("final_score")} | {c.get("band")}')

    return candidates


async def test_match_report(client, recruiter_token, candidates):
    if not candidates:
        log('Match report', False, 'No candidates to test with')
        return

    match_id = candidates[0].get('id') or candidates[0].get('match_id')
    if not match_id:
        log('Match report', False, f'No match id in candidate: {list(candidates[0].keys())}')
        return

    r = await client.get(f'{BASE}/api/matches/{match_id}/report',
        headers={'Authorization': f'Bearer {recruiter_token}'})
    ok = r.status_code == 200
    data = r.json() if ok else {}

    has_evidence = 'skill_evidence' in data
    has_roadmap = 'skill_gap_roadmap' in data
    has_questions = 'suggested_interview_questions' in data
    has_brief_url = 'recruiter_brief_url' in data
    has_candidate_url = 'candidate_brief_url' in data
    has_name = bool(data.get('candidate_name'))

    log('Match report returns 200', ok, f'status={r.status_code}')
    log('Report has skill evidence', has_evidence)
    log('Report has gap roadmap', has_roadmap)
    log('Report has interview questions', has_questions,
        f'questions={data.get("suggested_interview_questions", [])}')
    log('Report has recruiter_brief_url', has_brief_url,
        f'url={data.get("recruiter_brief_url")}')
    log('Report has candidate_brief_url', has_candidate_url)
    log('Report has candidate name', has_name,
        f'name={data.get("candidate_name")}')

    return match_id


async def test_recruiter_pdf(client, recruiter_token, match_id):
    if not match_id:
        log('Recruiter PDF brief', False, 'No match_id')
        return

    r = await client.get(
        f'{BASE}/api/matches/{match_id}/recruiter-brief/pdf',
        headers={'Authorization': f'Bearer {recruiter_token}'}
    )
    ok = r.status_code == 200
    is_pdf = r.headers.get('content-type', '').startswith('application/pdf')
    has_content = len(r.content) > 1000
    is_inline = 'inline' in r.headers.get('content-disposition', '')

    log('Recruiter PDF returns 200', ok, f'status={r.status_code}')
    log('Recruiter PDF content-type is PDF', is_pdf,
        f'content-type={r.headers.get("content-type")}')
    log('Recruiter PDF has content (> 1KB)', has_content,
        f'size={len(r.content)} bytes')
    log('Recruiter PDF opens inline', is_inline,
        f'disposition={r.headers.get("content-disposition")}')


async def test_candidate_pdf(client, seeker_token, match_id):
    if not match_id:
        log('Candidate PDF brief', False, 'No match_id')
        return

    seeker_matches_r = await client.get(f'{BASE}/api/matches',
        headers={'Authorization': f'Bearer {seeker_token}'})
    seeker_matches = seeker_matches_r.json() if seeker_matches_r.status_code == 200 else []

    if not seeker_matches or not isinstance(seeker_matches, list):
        log('Candidate PDF brief', False, 'No seeker matches found')
        return

    seeker_match_id = seeker_matches[0].get('id') or seeker_matches[0].get('match_id')
    if not seeker_match_id:
        log('Candidate PDF brief', False, 'No match id in seeker matches')
        return

    r2 = await client.get(
        f'{BASE}/api/matches/{seeker_match_id}/candidate-brief/pdf',
        headers={'Authorization': f'Bearer {seeker_token}'}
    )
    ok = r2.status_code == 200
    is_pdf = r2.headers.get('content-type', '').startswith('application/pdf')
    has_content = len(r2.content) > 1000

    log('Candidate PDF returns 200', ok, f'status={r2.status_code}')
    log('Candidate PDF is valid PDF', is_pdf and has_content,
        f'type={r2.headers.get("content-type")} size={len(r2.content)} bytes')


async def test_bias_check(client, recruiter_token):
    r = await client.post(f'{BASE}/api/jobs/bias-check',
        headers={'Authorization': f'Bearer {recruiter_token}'},
        json={'jd_text': 'Looking for a rockstar ninja developer. Must be young and hungry. Recent grad preferred. Top university only.'})
    ok = r.status_code == 200
    data = r.json() if ok else {}
    has_flags = 'bias_flags' in data
    has_risk = 'risk_level' in data
    flags_count = len(data.get('bias_flags', []))
    log('Bias check returns flags', ok and has_flags,
        f'status={r.status_code} flags={flags_count} risk={data.get("risk_level")}')


async def test_recruiter_stats(client, recruiter_token):
    r = await client.get(f'{BASE}/api/recruiter/stats',
        headers={'Authorization': f'Bearer {recruiter_token}'})
    ok = r.status_code == 200
    data = r.json() if ok else {}
    log('Recruiter stats', ok,
        f'status={r.status_code} data={data}')


async def test_create_job(client, recruiter_token):
    r = await client.post(f'{BASE}/api/jobs/create',
        headers={'Authorization': f'Bearer {recruiter_token}'},
        json={
            'title': 'Test Engineer Role',
            'description': 'We need a Python engineer with Docker and REST API experience.',
            'required_skills': ['Python', 'Docker'],
            'preferred_skills': ['FastAPI'],
            'location': 'Remote',
            'remote': True,
            'employment_type': 'full-time',
            'seniority': 'mid',
            'salary_min': 90000,
            'salary_max': 130000,
            'min_years_experience': 1,
            'education_required': 'any',
            'visa_sponsorship': True,
            'work_auth_required': [],
            'languages_required': [],
            'clearance_required': False
        })
    ok = r.status_code == 200
    data = r.json() if ok else {}
    has_job_id = 'job_id' in data
    log('Create new job', ok and has_job_id,
        f'status={r.status_code} job_id={data.get("job_id")} status={data.get("status")}')
    return data.get('job_id')


async def test_candidate_profile_endpoint(client, recruiter_token, candidates):
    if not candidates:
        log('Candidate profile endpoint', False, 'No candidates')
        return

    user_id = candidates[0].get('user_id')
    if not user_id:
        log('Candidate profile endpoint', False, 'No user_id in candidate')
        return

    r = await client.get(f'{BASE}/api/candidates/{user_id}/profile',
        headers={'Authorization': f'Bearer {recruiter_token}'})
    ok = r.status_code == 200
    data = r.json() if ok else {}
    log('Recruiter can fetch candidate profile', ok,
        f'status={r.status_code} fields={list(data.keys())[:8]}')


async def test_application_status(client, recruiter_token, candidates):
    if not candidates:
        log('Application status update', False, 'No candidates')
        return

    from supabase import create_client
    sb = create_client(os.getenv('SUPABASE_URL'), os.getenv('SUPABASE_SERVICE_ROLE_KEY'))
    apps = sb.table('applications').select('id').eq('job_id', DEMO_JOB_ID).limit(1).execute()

    if not apps.data:
        log('Application status update', False, 'No applications found in DB')
        return

    app_id = apps.data[0]['id']
    r = await client.patch(f'{BASE}/api/applications/{app_id}/status',
        headers={'Authorization': f'Bearer {recruiter_token}'},
        json={'status': 'shortlisted', 'notes': 'Test note from automated test'})
    ok = r.status_code == 200
    log('Application status update', ok, f'status={r.status_code}')


async def test_role_separation(client, seeker_token):
    r = await client.get(f'{BASE}/api/jobs/{DEMO_JOB_ID}/matches',
        headers={'Authorization': f'Bearer {seeker_token}'})
    not_crashed = r.status_code != 500
    log('Role separation: seeker on recruiter endpoint does not crash',
        not_crashed, f'status={r.status_code}')


async def run_all():
    print('=' * 60)
    print('TrustHire Backend — Full Test Suite')
    print('=' * 60)
    print()

    async with httpx.AsyncClient(timeout=30.0) as client:
        print('── AUTH ──────────────────────────────────────────────')
        await test_health(client)
        seeker_token, seeker_id = await test_seeker_login(client)
        recruiter_token, recruiter_id = await test_recruiter_login(client)
        await test_auth_required(client)
        await test_signup(client)

        print()
        print('── SEEKER ────────────────────────────────────────────')
        await test_get_profile(client, seeker_token)
        await test_profile_stats(client, seeker_token)
        await test_profile_status(client, seeker_token)
        await test_open_to_work(client, seeker_token)
        sync_job_id = await test_sync_trigger(client, seeker_token)
        await test_sync_status(client, seeker_token, sync_job_id)
        await test_seeker_matches(client, seeker_token)
        await test_recent_matches(client, seeker_token)

        print()
        print('── RECRUITER ─────────────────────────────────────────')
        await test_list_jobs(client, recruiter_token)
        await test_job_status(client, recruiter_token)
        candidates = await test_job_matches_with_names(client, recruiter_token)
        match_id = await test_match_report(client, recruiter_token, candidates or [])
        await test_recruiter_stats(client, recruiter_token)
        await test_bias_check(client, recruiter_token)
        await test_create_job(client, recruiter_token)
        await test_candidate_profile_endpoint(client, recruiter_token, candidates or [])

        print()
        print('── PDFs ──────────────────────────────────────────────')
        await test_recruiter_pdf(client, recruiter_token, match_id)
        await test_candidate_pdf(client, seeker_token, match_id)

        print()
        print('── APPLICATIONS ──────────────────────────────────────')
        await test_application_status(client, recruiter_token, candidates or [])

        print()
        print('── SECURITY ──────────────────────────────────────────')
        await test_role_separation(client, seeker_token)

    print()
    print('=' * 60)
    passed = sum(1 for _, ok in results if ok)
    total = len(results)
    print(f'RESULT: {passed}/{total} tests passed')

    failed = [(name, ok) for name, ok in results if not ok]
    if failed:
        print()
        print('Failed tests:')
        for name, _ in failed:
            print(f'  ❌ {name}')
    print('=' * 60)

asyncio.run(run_all())
