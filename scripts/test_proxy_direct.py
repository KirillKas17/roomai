import httpx
import asyncio

async def test_proxy():
    proxy_url = "http://127.0.0.1:10809"
    print(f"Testing with proxy: {proxy_url}")
    
    # Try different protocols for the proxy URL
    for p_url in ["http://127.0.0.1:10809", "socks5://127.0.0.1:10809"]:
        print(f"\n--- Protocol: {p_url.split('://')[0]} ---")
        try:
            async with httpx.AsyncClient(proxy=p_url, timeout=10.0) as client:
                resp = await client.get("https://api-inference.huggingface.co/models/gpt2")
                print(f"Success! Status: {resp.status_code}")
                return
        except Exception as e:
            print(f"Failed: {type(e).__name__}: {e}")

if __name__ == "__main__":
    asyncio.run(test_proxy())
