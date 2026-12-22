"""NF-03 측정. 1MB 텍스트 접수 · 상태 조회 지연 (python -m scripts.bench_analysis_nf03)."""
import argparse
import asyncio
import json
import platform
import statistics
import subprocess
import sys
import time
import uuid

import httpx

from app.analysis import settings
from app.analysis.samples import read_sample

TARGET_BYTES = 1_000_000


def one_megabyte_export() -> bytes:
    """합성 약속 대화를 1MB 까지 이어 붙인 PC 내보내기."""
    lines = read_sample("promise_pc.txt").decode("utf-8-sig").splitlines()
    head, body = lines[:3], [line for line in lines[3:] if line.strip()]
    out, size = list(head), sum(len(x.encode()) + 1 for x in head)
    while size < TARGET_BYTES:
        for line in body:
            out.append(line)
            size += len(line.encode()) + 1
    return "\n".join(out).encode("utf-8")


def pct(values: list[float], p: float) -> float:
    """p 백분위 (최근접 순위)."""
    ordered = sorted(values)
    return ordered[max(0, round(p / 100 * len(ordered) + 0.5) - 1)]


def summary(values: list[float]) -> dict:
    """ms 요약."""
    return {
        "n": len(values),
        "p50_ms": round(pct(values, 50) * 1000, 1),
        "p95_ms": round(pct(values, 95) * 1000, 1),
        "max_ms": round(max(values) * 1000, 1),
        "mean_ms": round(statistics.mean(values) * 1000, 1),
    }


async def serve(args) -> None:
    """측정용 서버 (별도 프로세스). 무거운 import 는 여기서만 (풀 프로세스가 가볍게 뜨도록)."""
    import uvicorn

    from app.analysis import router as analysis_router
    from app.auth import get_current_user
    from app.main import app
    from app.models import User
    from tests.analysis_fakes import InMemoryAnalysisRepository, MemoryStorage, SlowModel, make_worker

    class CountOnlyRepository(InMemoryAnalysisRepository):
        """벡터는 세기만 한다. 100건의 벡터를 메모리에 두면 측정 PC 가 디스크로 넘긴다."""

        async def complete(self, claim, outcome):
            done = await super().complete(claim, outcome)
            self.chunks[claim.id] = len(outcome.chunks)
            return done

    user = User(id=7, email="tester7@example.com", nickname="테스터7", password_hash="!")
    if args.db:
        repo = analysis_router.get_analysis_repository()
    else:
        repo = CountOnlyRepository()
    storage = MemoryStorage()
    worker = make_worker(repo, storage, model=SlowModel(args.delay))
    if args.no_work:
        async def idle(_id=None) -> bool:
            return False

        worker.run_once = idle
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[analysis_router.get_analysis_repository] = lambda: repo
    app.dependency_overrides[analysis_router.get_object_storage] = lambda: storage
    app.dependency_overrides[analysis_router.get_analysis_worker] = lambda: worker
    server = uvicorn.Server(uvicorn.Config(app, port=args.port, log_level="warning", lifespan="off"))
    await server.serve()


def stop_tree(process: subprocess.Popen) -> None:
    """서버와 그 계산 프로세스까지 끝낸다."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    else:
        process.terminate()
    process.wait()


async def run(args) -> dict:
    """서버 프로세스를 띄우고 접수 · 조회를 잰다."""
    command = [sys.executable, "-m", "scripts.bench_analysis_nf03", "--serve", "--port", str(args.port),
               "--delay", str(args.delay)] + (["--db"] if args.db else []) + (["--no-work"] if args.no_work else [])
    process = subprocess.Popen(command)
    try:
        return await measure(args)
    finally:
        stop_tree(process)


async def measure(args) -> dict:
    """접수 · 조회 · 완료 시간."""
    async with httpx.AsyncClient() as probe:
        for _ in range(200):
            try:
                await probe.get(f"http://127.0.0.1:{args.port}/v1/analyses/{uuid.uuid4()}")
                break
            except httpx.TransportError:
                await asyncio.sleep(0.1)

    body = one_megabyte_export()
    base = f"http://127.0.0.1:{args.port}/v1/analyses"
    accepted: dict[str, float] = {}
    post_times, get_times, failures = [], [], []
    statuses: dict[str, int] = {}

    async with httpx.AsyncClient(timeout=30) as client:

        async def post() -> None:
            started = time.perf_counter()
            r = await client.post(base, data={"kind": "interest"},
                                  files={"file": ("talk.txt", body, "text/plain")})
            took = time.perf_counter() - started
            if r.status_code != 202:
                failures.append(("POST", r.status_code))
                return
            post_times.append(took)
            accepted[r.json()["id"]] = time.monotonic()

        async def get(aid: str) -> None:
            started = time.perf_counter()
            r = await client.get(f"{base}/{aid}")
            took = time.perf_counter() - started
            if r.status_code != 200:
                failures.append(("GET", r.status_code))
                return
            get_times.append(took)
            statuses[r.json()["status"]] = statuses.get(r.json()["status"], 0) + 1

        async def user(n: int, job) -> None:
            for _ in range(n):
                await job()

        for _ in range(args.warmup):
            await asyncio.gather(*(post() for _ in range(args.users)))
        post_times.clear()
        warm_ids = set(accepted)

        await asyncio.gather(*(user(args.per_user, post) for _ in range(args.users)))
        ids = [aid for aid in accepted if aid not in warm_ids]

        cursor = iter(ids * 2)
        await asyncio.gather(*(user(args.per_user, lambda: get(next(cursor))) for _ in range(args.users)))

        done: dict[str, float] = {}
        deadline = time.monotonic() + args.finish_timeout
        while len(done) < len(ids) and time.monotonic() < deadline:
            for aid in ids:
                if aid in done:
                    continue
                try:
                    r = await client.get(f"{base}/{aid}")
                except httpx.TimeoutException:
                    failures.append(("POLL", "timeout"))
                    continue
                if r.json()["status"] in ("ready", "failed"):
                    done[aid] = time.monotonic() - accepted[aid]
            await asyncio.sleep(0.2)

    return {
        "env": {"python": sys.version.split()[0], "os": platform.platform(), "cpu": platform.processor(),
                "repository": "PostgreSQL" if args.db else "memory", "cpu_slots": settings.CPU_SLOTS, "cpu_mode": settings.CPU_MODE,
                "model": "판독 안 함" if args.no_work else f"RuleBasedModel + {args.delay}s 지연",
                "users": args.users, "per_user": args.per_user, "warmup": args.warmup, "file_bytes": len(body)},
        "post_accept": summary(post_times),
        "get_status": summary(get_times),
        "status_seen": statuses,
        "finish_seconds": summary(list(done.values())) if done else None,
        "finished": len(done),
        "failures": failures,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", action="store_true", help="DATABASE_URL 의 PostgreSQL 사용")
    parser.add_argument("--users", type=int, default=10)
    parser.add_argument("--per-user", type=int, default=12)
    parser.add_argument("--warmup", type=int, default=1, help="동시 사용자 수만큼 한꺼번에 보내는 예열 횟수")
    parser.add_argument("--delay", type=float, default=5.0)
    parser.add_argument("--no-work", action="store_true", help="판독 없이 접수만 (기준선)")
    parser.add_argument("--finish-timeout", type=float, default=900, help="판독 완료를 기다릴 최대 초")
    parser.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.serve:
        asyncio.run(serve(args))
        return
    result = asyncio.run(run(args))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
