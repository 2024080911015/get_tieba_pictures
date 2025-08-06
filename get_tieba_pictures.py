import asyncio
from playwright.async_api import async_playwright, TimeoutError
from playwright_stealth import Stealth
import aiofiles
import aiohttp
import os

# --- [优化] 最佳实践：将可配置项定义为常量 ---
OUTPUT_DIR = "downloaded_images"  # 定义存放图片的文件夹名称


async def get_links(url: str):
    # [健壮性] 将 all_links 定义在 try 外部，确保即使出错也能返回一个空列表
    all_links = []
    async with Stealth().use_async(async_playwright()) as p:
        # [提示] 每次调用此函数都启动一个新浏览器，效率较低。
        # 在大型项目中，建议将 browser 或 page 对象作为参数传递，以复用同一个浏览器实例。
        # 但根据您的要求，我们保留此逻辑不变。
        browser = await p.chromium.launch(headless=False)
        try:
            # [健壮性] 增加对 cookies.json 文件不存在的异常处理
            content = await browser.new_context(storage_state="cookies.json")
        except FileNotFoundError:
            print("[警告] 未找到 cookies.json 文件，将以未登录状态继续。")
            content = await browser.new_context()

        page = await content.new_page()

        try:
            # [健壮性] goto 和 wait_for_load_state 是最容易超时的部分
            print(f"正在打开列表页: {url}")
            await page.goto(url=url, timeout=60000)  # 延长超时时间
            await page.wait_for_load_state("networkidle", timeout=30000)
        except TimeoutError:
            print(f"[错误] 打开或加载列表页 {url} 超时，跳过此任务。")
            await browser.close()
            return []  # 发生严重错误，返回空列表
        except Exception as e:
            print(f"[严重错误] 访问列表页时发生未知错误: {e}")
            await browser.close()
            return []

        t = 0
        while True:
            # ... 您的滚动逻辑保持不变 ...
            for i in range(20):
                print(f"正在进行第{i + 1}次滚动")
                await page.evaluate("window.scrollBy(0,1000)")
                await asyncio.sleep(1)

            # ... 您的链接提取逻辑保持不变 ...
            all_links_locator = page.locator("a.j_th_tit")
            count = await all_links_locator.count()
            if count > 0:
                for i in range(count):
                    locator = all_links_locator.nth(i)
                    link = await locator.get_attribute("href")
                    if link:  # 确保 link 不是 None
                        complete_link = "https://tieba.baidu.com" + link
                        # [优化] 避免添加重复的帖子链接
                        if complete_link not in all_links:
                            all_links.append(complete_link)
            else:
                print("本页没有找到任何帖子")

            # [健壮性] 对点击“下一页”的操作进行更具体的异常捕获
            try:
                next_page_button = page.locator(".next.pagination-item")
                if await next_page_button.is_visible(timeout=5000):
                    await next_page_button.click()
                else:
                    print("未找到'下一页'按钮，采集结束。")
                    break
            except TimeoutError:
                print("[信息] '下一页'按钮不可见或已是最后一页，采集结束。")
                break  # 找不到下一页按钮，正常结束循环
            except Exception as e:
                print(f"[警告] 点击'下一页'时发生意外错误: {e}")
                break  # 发生意外，也结束循环

            t += 1
            print(f"第{t}页完成")
            if t > 1:
                break

        print("列表页链接获取完成")
        await browser.close()
        return all_links


async def get_pictures(url: str, pictures_links: list):
    async with Stealth().use_async(async_playwright()) as p:
        browser = await p.chromium.launch(headless=True)
        try:
            content = await browser.new_context(storage_state="cookies.json")
        except FileNotFoundError:
            content = await browser.new_context()

        page = await content.new_page()

        try:
            # [健壮性] 包裹详情页的访问过程
            print(f"正在打开帖子详情页: {url}")
            await page.goto(url=url, timeout=60000)
            await page.wait_for_load_state("networkidle", timeout=30000)
        except TimeoutError:
            print(f"[错误] 打开帖子 {url} 超时，跳过此链接。")
            await browser.close()
            return  # 直接返回，不影响主流程
        except Exception as e:
            print(f"[错误] 访问帖子 {url} 时发生未知错误: {e}")
            await browser.close()
            return

        for i in range(10):
            print(f"正在对帖子 {url[:50]}... 进行第{i + 1}次滚动")
            await page.evaluate("window.scrollBy(0,1000)")
            await asyncio.sleep(1)

        locators = page.locator(".BDE_Image")
        count = await locators.count()
        print(f"在帖子 {url[:50]}... 中找到 {count} 张图片。")
        for i in range(count):
            locator = locators.nth(i)
            try:
                link = await locator.get_attribute("src")  # 图片地址通常在 src 属性
                if link and link not in pictures_links:  # [优化] 避免添加重复的图片链接
                    pictures_links.append(link)
            except Exception as e:
                print(f"[警告] 获取第 {i + 1} 个图片链接时出错: {e}")

        await browser.close()


async def main():
    url = "https://tieba.baidu.com/f?kw=%E5%88%BB%E6%99%B4&fr=index&fp=0&ie=utf-8"

    # --- [健壮性] 自动创建用于存放图片的文件夹 ---
    try:
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        print(f"图片将保存在 '{OUTPUT_DIR}' 文件夹中。")
    except OSError as e:
        print(f"[严重错误] 创建输出文件夹 '{OUTPUT_DIR}' 失败: {e}")
        return  # 如果文件夹都创建不了，直接退出

    try:
        all_links = await get_links(url)
        if not all_links:
            print("[结束] 未能获取到任何帖子链接，程序退出。")
            return
    except Exception as e:
        print(f"[严重错误] 获取帖子链接列表时发生致命错误，程序退出: {e}")
        return

    pictures_links = []
    print(f"\n即将开始处理 {len(all_links)} 个帖子链接...\n")
    for i, tiezi_link in enumerate(all_links):
        print(f"--- 开始处理第 {i + 1}/{len(all_links)} 个帖子 ---")
        try:
            await get_pictures(tiezi_link, pictures_links)
        except Exception as e:
            print(f"[严重错误] 处理链接 {tiezi_link} 时主流程崩溃: {e}")
            pass

    print(f"\n\n采集完成！总共找到 {len(pictures_links)} 个图片链接，准备开始下载...")

    # --- [健壮性] 优化下载流程 ---
    async with aiohttp.ClientSession() as session:
        for i, pic_url in enumerate(pictures_links):
            if not pic_url or not pic_url.startswith('http'):
                print(f"⚠️ 第 {i + 1} 个链接 '{pic_url}' 无效或格式不正确，已跳过。")
                continue

            try:
                # 从URL中提取文件名，如果失败则使用索引作为文件名
                filename = os.path.basename(pic_url.split('?')[0])  # 去掉URL参数
                if not filename:
                    filename = f"{i}.jpg"

                output_path = os.path.join(OUTPUT_DIR, filename)

                print(f"({i + 1}/{len(pictures_links)}) 正在下载: {pic_url}")
                async with session.get(pic_url, timeout=30) as response:
                    # 检查HTTP响应状态
                    if response.status == 200:
                        content = await response.read()
                        async with aiofiles.open(output_path, "wb") as f:
                            await f.write(content)
                        print(f"✅ 下载成功: {filename}")
                    else:
                        print(f"❌ 下载失败: {pic_url} (状态码: {response.status})")

            except asyncio.TimeoutError:
                print(f"❌ 下载超时: {pic_url}")
            except aiohttp.ClientError as e:
                print(f"❌ 下载网络错误: {pic_url} ({e})")
            except Exception as e:
                print(f"❌ 下载时发生未知严重错误: {pic_url} ({e})")

    print("\n--- 所有任务完成，程序结束 ---")


if __name__ == "__main__":
    asyncio.run(main())
