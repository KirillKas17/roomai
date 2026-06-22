import asyncio, os, sys, time
sys.stdout.reconfigure(encoding='utf-8')
for k in ['HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy']:
    os.environ.pop(k, None)
import httpx

OUTPUT_SCHEMA_HINT = '{"room_type":"","style_hint":"","lifestyle":[],"emotion":[],"hospitality_inspiration":[],"luxury_level":"low|medium|high","materials":[],"atmosphere":[],"design_goal":"","confidence":{"lifestyle":0.5,"emotion":0.5,"materials":0.5,"hospitality":0.5}}'

async def test():
    start = time.time()
    prompt = f"Output JSON schema: {OUTPUT_SCHEMA_HINT}\n\nExtract design intent from: modern bedroom"
    async with httpx.AsyncClient(timeout=120.0, trust_env=False) as client:
        r = await client.post(
            'http://127.0.0.1:11434/api/chat',
            json={
                'model': 'qwen3:4b',
                'messages': [
                    {'role': 'system', 'content': 'You are an interior design intent reasoning engine. Output ONLY valid JSON.'},
                    {'role': 'user', 'content': prompt}
                ],
                'stream': False
            }
        )
        print(f'Status: {r.status_code}')
        data = r.json()
        resp = data.get('message', {}).get('content', '')
        print(f'Time: {time.time()-start:.1f}s')
        print(f'Response: {resp}')

if __name__ == '__main__':
    asyncio.run(test())