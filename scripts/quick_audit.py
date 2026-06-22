import asyncio, json, time, os
for k in ['HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy']:
    os.environ.pop(k, None)

async def test(model):
    import httpx
    start = time.time()
    r = await httpx.AsyncClient(timeout=60.0, trust_env=False).post(
        'http://127.0.0.1:11434/api/chat',
        json={
            'model': model,
            'messages': [{'role': 'user', 'content': 'Output JSON {"room_type":"bedroom","style_hint":"modern","lifestyle":[],"emotion":[],"hospitality_inspiration":[],"luxury_level":"medium","materials":[],"atmosphere":[],"design_goal":"","confidence":{"lifestyle":0.5,"emotion":0.5,"materials":0.5,"hospitality":0.5}}. Input: modern bedroom'}],
            'stream': False
        }
    )
    elapsed = time.time() - start
    data = r.json()
    resp = data.get('message', {}).get('content', '')
    valid = json.loads(resp) if resp else None
    return model, elapsed, valid is not None, resp[:100]

async def main():
    models = ['llama3.1:8b-instruct-q4_0', 'qwen3:4b', 'qwen3.5:9b']
    for m in models:
        r = await test(m)
        print(f"{r[0]}: {r[1]:.1f}s valid={r[2]} resp={r[3][:50]!r}")

asyncio.run(main())