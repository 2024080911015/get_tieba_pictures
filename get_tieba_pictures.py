import asyncio
from playwright.async_api import async_playwright
from playwright_stealth import Stealth


async def get_links(url:str):
    async with Stealth().use_async(async_playwright()) as p:
        browser=await p.chromium.launch(headless=False)
        content=await browser.new_context(storage_state="cookies.json")
        page=await content.new_page()
        await page.goto(url=url,timeout=6000)
        await  page.wait_for_load_state("networkidle")
        t=0
        all_links=[]
        while True:
            for i in range(20):
                print(f"正在进行第{i}次滚动")
                await page.evaluate("window.scrollBy(0,1000)")
                await asyncio.sleep(1)
            all_links_locator = page.locator("a.j_th_tit")
            count = await all_links_locator.count()
            if count > 0:
                for i in range(count):
                    locator = all_links_locator.nth(i)
                    link = await locator.get_attribute("href")
                    complete_link = "https://tieba.baidu.com" + str(link)
                    all_links.append(complete_link)
            else:
                print("没有找到任何帖子")
            try:
                next_page_button=page.locator(".next.pagination-item")
                await next_page_button.click()
                if await next_page_button.count()<=0:
                    break
            except Exception as e:
                print(e)
                pass

            t=t+1
            print(f"第{t}页完成")
            if t>3:
                break
        print("滚动完成")

        return all_links




async def main():
    url="https://tieba.baidu.com/f?kw=%E5%88%BB%E6%99%B4&fr=index&fp=0&ie=utf-8"
    all_links=await get_links(url)
    print(all_links)
if __name__=="__main__":
    asyncio.run(main())


