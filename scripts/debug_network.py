import httpx
import asyncio

async def test():
    urls = [
        "https://www.google.com",
        "https://huggingface.co",
        "https://router.huggingface.co/hf-inference",
    ]
    async with httpx.AsyncClient() as client:
        for url in urls:
            try:
                resp = await client.get(url, timeout=5.0)
                print(f"{url}: Success ({resp.status_code})")
            except Exception as e:
                print(f"{url}: Failed ({type(e).__name__}: {e})")

    print("\n--- Testing with trust_env=False ---")
    async with httpx.AsyncClient(trust_env=False) as client:
        for url in urls:
            try:
                resp = await client.get(url, timeout=5.0)
                print(f"{url}: Success ({resp.status_code})")
            except Exception as e:
                print(f"{url}: Failed ({type(e).__name__}: {e})")

if __name__ == "__main__":
    asyncio.run(test())
