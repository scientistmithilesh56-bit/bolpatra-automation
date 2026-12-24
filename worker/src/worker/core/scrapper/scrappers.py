from datetime import datetime
from contextvars import ContextVar
from pathlib import Path
from worker.core.scrapper.utils import download_pdf, downloader
import os
from dotenv import load_dotenv
import re
import requests
import json
from playwright.sync_api import BrowserContext, Page
import time

load_dotenv()
IS_DOCKER = bool(os.getenv("INSIDE_DOCKER", False))

_processing_date = ContextVar(
    "scrapper_processing_date",
    default=datetime.now().strftime("%Y-%m-%d"),
)
paper_dir = Path("/data") if IS_DOCKER else Path("./data")

if not paper_dir.exists():
    paper_dir.mkdir()

class _ProcessingDate:
    def __str__(self):
        return _processing_date.get()

    def __format__(self, format_spec):
        return format(_processing_date.get(), format_spec)


class _ProcessingDirectory:
    def __current_path(self):
        return paper_dir / _processing_date.get()

    def __getattr__(self, name):
        return getattr(self.__current_path(), name)

    def __truediv__(self, other):
        return self.__current_path() / other


date = _ProcessingDate()
today_dir = _ProcessingDirectory()
today_dir.mkdir(parents=True, exist_ok=True)


def set_processing_date(value: str):
    return _processing_date.set(value)


def reset_processing_date(token) -> None:
    _processing_date.reset(token)



def abhiyan(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    page.locator(
        "xpath=/html/body/div/div[1]/div[2]/main/div[1]/div/div[2]/div[1]"
    ).click()
    page.wait_for_load_state()
    page.locator(
        "xpath=/html/body/div/div[1]/div[2]/main/div[1]/div/div/div[1]/a"
    ).click()
    page.wait_for_load_state()

    pdf_url = page.query_selector(
        "xpath=/html/body/div/div[1]/div[2]/main/div[1]/div/div/div[1]/a"
    ).get_attribute("href")
    page.wait_for_load_state()

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def adarsha_samaj(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    with page.expect_download() as download_info:
        page.locator("xpath=/html/body/div[5]/div[2]/div[1]").click()
        pdf_link = download_info.value.url

    # page.locator("xpath=/html/body/div[5]/div[2]/div[1]").click()
    # page.wait_for_load_state()
    # print("Waiting for 15 sec")
    # time.sleep(15)
    # page.screenshot(path="afrasha.png")
    # # page.wait_for_url("**/*.pdf")
    # pdf_link = page.url
    # print(page.url)


    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_link, pdf_path)
    return pdf_path


def annapurna_post(page: Page, context: BrowserContext, name:str, url:str):
    # url = "https://annapurnapost.com/epaper/"  # <<<<<<<<<<<<<
    raise ValueError("Skipped")
    page.goto(url)
    # page.goto(url)
    page.wait_for_load_state()

    view_btn_loc = "xpath=/html/body/main/div[1]/div[1]/div[4]/button[2]"
    page.locator(view_btn_loc).click()
    page.wait_for_load_state()

    links = page.locator("//html/body/div[3]/div/div/div[2]//div/a")
    count = links.count()
    hrefs = [links.nth(i).get_attribute("href") for i in range(count)]

    pdf_dir = today_dir / name / "raw" / "pages"
    pdf_dir.mkdir(parents=True, exist_ok=True)

    for i, href in enumerate(hrefs, start=1):
        img_path = pdf_dir / f"{date}_{name}_{i}.jpeg"
        response = requests.get(href)
        if response.status_code == 200:
            with open(img_path, "wb") as f:
                f.write(response.content)
        else:
            (today_dir / name / "error.txt").write_text(
                f"{response.status_code}\n{response.text}"
            )


def arthik(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    page.locator(
        "xpath=/html/body/main/div/div/article/div/div/div/div[1]/div"
    ).click()
    page.wait_for_selector("xpath=/html/body/div[6]/div[2]/div[4]")

    download_btn = page.locator(
        "xpath=/html/body/div[6]/div[2]/div[4]/div[10]/div/a"
    )
    pdf_url = download_btn.get_attribute("href")

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def butwal_today(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    page.locator("xpath=/html/body/div[5]/div[2]/div[1]/div/div/a").click()
    page.wait_for_load_state()

    pdf_url = page.query_selector(
        "xpath=/html/body/div[5]/div[2]/div[1]/iframe"
    ).get_attribute("src")

    # Regular expression pattern to match the PDF link
    pattern = r"pdf=(https://[^ ]+\.pdf)"
    pdf_url = re.findall(pattern, pdf_url)[0]

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def chitwan_post(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    page.locator(
        "xpath=/html/body/div[6]/section[2]/div/div[1]/div[1]/div/div/div/a"
    ).click()
    page.wait_for_load_state()

    with page.expect_response(
        lambda response: response.request.url.endswith(".pdf")
    ) as response_info:
        response = response_info.value
        pdf_url = response.url

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path, spoof=True)
    return pdf_path


def dainik_lumbini(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    pdf_url = page.query_selector(
        "xpath=/html/body/section[1]/div/div/li[1]/h1/a"
    ).get_attribute("href")
    page.wait_for_load_state()

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def dhaulagiri_star_national_weekly(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    page.locator(
        "xpath=/html/body/section[1]/div/div/div/div/div[1]/div[1]/div/a"
    ).click()
    page.wait_for_load_state()

    with page.expect_response(
        lambda response: ".pdf" in response.url
    ) as response_info:
        page.wait_for_load_state("networkidle")
        response = response_info.value
        pdf_url = response.url

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def dhorpatan_news(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    page.locator(
        "xpath=/html/body/section[1]/div/div/div/div/div[1]/div[1]/div/a"
    ).click()
    page.wait_for_load_state()

    with page.expect_response(
        lambda response: ".pdf" in response.url
    ) as response_info:
        response = response_info.value
        pdf_url = response.url

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def gorkhapatra(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    with context.expect_page() as new_page_info:
        page.locator("//html/body/div[1]/div/div[1]/div/div[1]").click()
    new_page = new_page_info.value
    new_page.wait_for_load_state()
    download = downloader(new_page, element='//*[@id="download"]')
    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download.save_as(pdf_path)
    return pdf_path


def himalayan_times_nepali(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.locator(".df-ui-more").click()
    download = downloader(page, element=".df-ui-download")

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download.save_as(pdf_path)
    return pdf_path


def himali_suskera(page: Page, context: BrowserContext, name:str, url:str):
    # "url": "http://www.himalisuskera.com./"
    page.goto(url)
    page.wait_for_load_state()

    page.locator(
        "xpath=/html/body/div[2]/nav/div/div/div[2]/ul/li[12]/a"
    ).click()
    page.wait_for_load_state()

    page.locator(
        "xpath=/html/body/div[3]/div/div/div/div/div[2]/div[1]/div[2]/a"
    ).click()
    page.wait_for_load_state()

    pdf_url = page.locator(
        "xpath=/html/body/div[3]/div/div/div/article/section/iframe"
    ).get_attribute("src")

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def jaleshwor_today(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    page.locator("xpath=/html/body/nav/div/div/ul/li[14]/a").click()
    page.wait_for_load_state()

    page.locator(
        "xpath=/html/body/section[3]/div/div/div/div[2]/div[1]/div/figure/a[2]"
    ).click()
    page.wait_for_load_state()

    pdf_url = page.query_selector(
        "xpath=/html/body/section[3]/div/div[2]/div[1]/div/div[2]/p[2]/a"
    ).get_attribute("href")
    page.wait_for_load_state()

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def jana_astha_national_weekly(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    with page.expect_response(
        lambda response: ".pdf" in response.url
    ) as response_info:
        page.wait_for_load_state("networkidle")
        response = response_info.value
        pdf_url = response.url

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def janakpur_today(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    for i in range(10):
        page.keyboard.press("Escape")
        page.wait_for_load_state()

    page.locator("xpath=/html/body/div[4]/div[2]/div[1]/div/div[1]/a").click()
    page.wait_for_load_state()

    pdf_url = page.query_selector(
        "xpath=/html/body/section/div/div/div[1]/div/div[1]/p/a"
    ).get_attribute("href")
    page.wait_for_load_state()

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def janasawal(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()
    pdf_urls = []
    page.on(
        "response",
        lambda response: (
            pdf_urls.append(response.url)
            if "pdf" in response.headers.get("content-type", "")
            else None
        ),
    )
    page.locator("xpath=/html/body/div/div/div[2]/a[1]").click()
    page.wait_for_load_state("networkidle")
    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_urls[0], pdf_path)
    return pdf_path


def jana_sangarsha(page: Page, context: BrowserContext, name:str, url:str):
    raise  ValueError("skip")
    print("Initiating Jana Sangarsha")
    # page.goto("https://www.dainikpatra.com/epaper/category/epaper/") # <<<<<<<<<<<<<
    page.goto(url)
    page.wait_for_load_state()

    page.locator(
        "xpath=/html/body/div/section[3]/div/div/div/div/div[2]/article/div[1]/a"
    ).click()
    page.wait_for_load_state()

    next_arrow_loc = "xpath=/html/body/div/section[3]/div/div/div/article/div[2]/div[2]/div/div/div[1]/div[2]/span"
    page.wait_for_selector(next_arrow_loc)

    next_arrow_state_loc = "xpath=/html/body/div/section[3]/div/div/div/article/div[2]/div[2]/div/div/div[1]/div[2]"
    style = page.locator(next_arrow_state_loc).get_attribute("style")
    while "pointer-events: none;" not in style:
        page.locator(next_arrow_loc).click()
        page.wait_for_load_state()
        time.sleep(2)
        style = page.locator(next_arrow_state_loc).get_attribute("style")

    # Get all requests from Network tab
    response_list = page.evaluate(
        "() => performance.getEntriesByType('resource')"
    )

    # Filter JPG URLs that start with "Jana"
    image_urls = []
    img_formats = ["jpg", "jpeg", "png"]
    for entry in response_list:
        response_name = entry["name"].lower()
        extension = response_name.split(".")[-1]
        if extension not in img_formats:
            continue
        if "jana" not in response_name:
            continue
        if "thumbnail" in response_name:
            continue
        if "logo" in response_name:
            continue
        if not "scaled" in response_name:
            continue
        if entry["name"] in image_urls:
            continue
        image_urls.append(entry["name"])

    # Download each image
    dir = today_dir / name / "raw" / "pages"
    dir.mkdir(parents=True, exist_ok=True)

    for i, img_url in enumerate(image_urls, start=1):
        file_path = dir / f"{date}_{name}_{i}.jpeg"

        response = requests.get(img_url, stream=True)
        if response.status_code == 200:
            with open(file_path, "wb") as f:
                for chunk in response.iter_content(1024):
                    f.write(chunk)
        else:
            (today_dir / name / "error.txt").write_text(
                f"{response.status_code}\n{response.text}"
            )


def kantipur(page: Page, context: BrowserContext, name:str, url:str):

    # Login to Kantipur website
    page.goto(url)
    page.wait_for_load_state()
    page.query_selector('//*[@id="txtEmail"]').fill(
        os.environ["KANTIPUR_USER"]
    )
    page.query_selector('//*[@id="txtPassword"]').fill(
        os.environ["KANTIPUR_KEY"]
    )
    page.query_selector('//*[@id="login-btn"]').click()
    page.wait_for_load_state()

    # Download Kantipur
    page.wait_for_selector('//*[@id="subscriptionContainer"]/div[1]/div[1]')
    page.query_selector(
        '//*[@id="subscriptionContainer"]/div[1]/div[1]'
    ).click()
    page.wait_for_load_state()
    download = downloader(page, element="//html/body/header/div[3]")
    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download.save_as(pdf_path)
    return pdf_path

    # # Download Kathmandu Post
    # page.go_back()
    # page.wait_for_selector('//*[@id="subscriptionContainer"]/div[1]/div[2]')
    # page.query_selector(
    #     '//*[@id="subscriptionContainer"]/div[1]/div[2]'
    # ).click()
    # page.wait_for_load_state()
    # download = downloader(page, element="//html/body/header/div[3]")
    # pdf_dir = today_dir / "Kathmandu Post" / "raw"
    # pdf_dir.mkdir(parents=True, exist_ok=True)
    # download.save_as(f"{pdf_dir}/{date}_Kathmandu Post.pdf")
    # return pdf_path


def kathmandu_post(page: Page, context: BrowserContext, name:str, url:str):
    kathmandu_path = today_dir / name / "raw" / f"{date}_{name}.pdf"
    if not kathmandu_path.exists():
        # Kantipur Login ✅
        page.goto(url)
        page.wait_for_load_state()
        page.query_selector('//*[@id="txtEmail"]').fill(
            os.environ["KANTIPUR_USER"]
        )
        page.query_selector('//*[@id="txtPassword"]').fill(
            os.environ["KANTIPUR_KEY"]
        )
        page.query_selector('//*[@id="login-btn"]').click()
        page.wait_for_load_state()

        page.wait_for_selector(
            '//*[@id="subscriptionContainer"]/div[1]/div[2]'
        )
        page.query_selector(
            '//*[@id="subscriptionContainer"]/div[1]/div[2]'
        ).click()
        page.wait_for_load_state()
        download = downloader(page, element="//html/body/header/div[3]")

        pdf_dir = today_dir / name / "raw"
        pdf_dir.mkdir(parents=True, exist_ok=True)
        pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
        download.save_as(pdf_path)
        return pdf_path
    else:
        pass


def karobar_danik(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    page.locator("xpath=/html/body/div/main/div/div/div[1]/div[1]/div[1]/div/div/h3/a").click()
    page.wait_for_load_state()

    with page.expect_response(
        lambda response: ".pdf" in response.url
    ) as response_info:
        response = response_info.value
        pdf_url = response.url

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path

    # pdf_dir = today_dir / name / "raw"
    # pdf_dir.mkdir(parents=True, exist_ok=True)
    # pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    # download_pdf(pdf_url, pdf_path)


def mechikali_old(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    page.locator("xpath=/html/body/div[1]/div[1]/div/div[2]/h2/a").click()
    page.wait_for_load_state()

    with page.expect_response(
        lambda response: ".pdf" in response.url
    ) as response_info:
        page.wait_for_load_state("networkidle")
        response = response_info.value
        pdf_url = response.url

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def mechikali(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    page.locator("xpath=/html/body/div[1]/div[1]/div/div[2]/h2/a").click()
    page.wait_for_load_state()

    flip_book = page.locator("._3d-flip-book")
    pdf_url = flip_book.get_attribute("data-pdf")

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def madhyanha(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()
    pdf_url = page.locator(
        "xpath=/html/body/section[4]/div/div[1]/div/div[1]/a"
    ).get_attribute("href")

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(
        f"https://madhyanhadaily.com{pdf_url}",
        pdf_path,
    )
    return pdf_path


def majdoor_dainik(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()
    download = downloader(
        page,
        element="xpath=/html/body/main/div/div/div[2]/div[1]/div/a/span",
    )
    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download.save_as(pdf_path)
    return pdf_path


def naya_patrika(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()
    page.query_selector('//*[@id="username"]').fill(
        os.environ["NAYA_PATRIKA_USER"]
    )
    page.query_selector('//*[@id="password"]').fill(
        os.environ["NAYA_PATRIKA_KEY"]
    )
    page.query_selector('//*[@id="formContent"]/form/div[5]/input').click()
    page.wait_for_selector('//*[@id="datetimepicxker2"]/span[2]/a')
    time.sleep(5)

    pdf_url = page.query_selector(
        '//*[@id="datetimepicxker2"]/span[2]/a'
    ).get_attribute("href")

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def nepal_samachar(page: Page, context: BrowserContext, name:str, url:str):
    page.goto("https://epaper.newsofnepal.com/")
    page.wait_for_load_state()

    page.locator("xpath=/html/body/div[3]/div/div[1]/a").click()
    page.wait_for_load_state()

    response_list = page.evaluate(
        "() => performance.getEntriesByType('resource')"
    )
    response_list.reverse()
    for entry in response_list:
        if entry["name"].endswith(".pdf"):
            pdf_url = entry["name"]
            break

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path, spoof=True)
    return pdf_path


def pokhara_patra(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    page.locator("xpath=/html/body/div[1]/header/nav/div/ul/li[7]").click()
    page.wait_for_load_state()

    page.locator('//*[@id="content"]/div[2]/div/article[1]/div/h2/a').click()
    page.wait_for_load_state()
    page.wait_for_selector(
        "xpath=/html/body/div[1]/div[2]/div[1]/article/div[2]/a"
    )

    pdf_url = page.query_selector(
        "xpath=/html/body/div[1]/div[2]/div[1]/article/div[2]/a"
    ).get_attribute("href")

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def prabhab_dainik(page: Page, context: BrowserContext, name:str, url:str):

    page.goto(url, wait_until="domcontentloaded")
    page.wait_for_load_state()
    page.locator('//*[@id="content"]/div/div/aside/section/div/div[1]').click()
    page.wait_for_load_state()
    pdf_url = page.query_selector(
        '//*[@id="content"]/div/div/aside/section/div[3]/div/iframe'
    ).get_attribute("src")

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def prateek_daily(page: Page, context: BrowserContext, name:str, url:str):
    page.goto("https://eprateekdaily.com/")
    # page.goto(url)
    page.wait_for_load_state()
    paper_loc = (
        "xpath=/html/body/div[2]/div[5]/div/div[1]/div[2]/div/div/article/a"
    )
    page.click(paper_loc)
    page.wait_for_load_state()
    view_btn_loc = (
        "xpath=/html/body/div[2]/div[3]/div/div[1]/div[2]/div/p/strong/span/a"
    )
    link = page.locator(view_btn_loc).get_attribute("href")

    urls = []

    def handle_response(response:str, url:str):
        urls.append(response.url)

    page.on("response", handle_response)
    try:
        page.goto(link)
    except Exception as e:
        pass
    pdf_url = None
    for url in urls:
        if ".pdf" in url:
            pdf_url = url
            break

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    if pdf_url:
        pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
        download_pdf(pdf_url, pdf_path, spoof=True)
        return pdf_path
    else:
        # (today_dir / name / "error.txt").write_text(f"PDF URL not found")
        raise ValueError("PDF URL not found")


def prati_din(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    pdf_url = page.query_selector(
        "xpath=/html/body/div[6]/div[2]/div/div[2]/div[1]/div/div[2]/p[3]/a"
    ).get_attribute("href")
    page.wait_for_load_state()

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def purwanchal_daily(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    page.locator(
        "xpath=/html/body/div[6]/div[2]/div/div/div/div[3]/div/div/div/div/div[1]/div/div/div/h4/a"
    ).click()

    pdf_url = page.locator(
        "xpath=/html/body/div[6]/div[2]/div/div[2]/div[1]/div/article/div[2]/p[1]/a[1]"
    ).get_attribute("href")

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def rajdhani(page: Page, context: BrowserContext, name:str, url:str):
    page.goto("https://rajdhani.com.np/")
    # page.goto(url)
    page.wait_for_load_state()
    time.sleep(5)
    response_list = page.evaluate(
        "() => performance.getEntriesByType('resource')"
    )

    pdf_url = None
    for response in response_list:
        if response["name"].endswith(".pdf"):
            pdf_url = response["name"]
            break

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)

    if pdf_url:
        pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
        download_pdf(pdf_url, pdf_path)
        return pdf_path
    else:
        (today_dir / name / "error.txt").write_text(f"PDF URL not found")
        raise ValueError("PDF URL not found")


def rajbiraj_dainik(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    pdf_url = page.query_selector(
        "xpath=/html/body/div[2]/div/div/div[1]/div[1]/div[1]/div/a"
    ).get_attribute("href")
    page.wait_for_load_state()

    pdf_url = f"https://rajbirajdainik.com.np{pdf_url}"

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def rising_nepal(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()
    with context.expect_page() as new_page_info:
        page.locator("xpath=/html/body/div[1]/div/div[1]/div/div[1]/a").click()
    new_page = new_page_info.value
    new_page.wait_for_load_state()
    download = downloader(
        new_page,
        element="xpath=/html/body/div[1]/div[2]/div[7]/div/div[1]/div[2]/button[2]",
    )

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download.save_as(pdf_path)
    return pdf_path


def sajha_kura_dainik(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    page.locator(
        (
            "xpath=/html/body/header/div[3]/div[1]/div/nav/div[1]/div[2]/ul/li[12]/a"
        )
    ).click()
    page.wait_for_load_state()

    pdf_url = page.query_selector(
        "xpath=/html/body/div[2]/section/div/div/div/div/div[1]/div/div/div/h4/a"
    ).get_attribute("href")
    page.wait_for_load_state()

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def samadhan(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()
    page.query_selector(
        '//*[@id="single"]/div/div[3]/div[2]/div/div[1]/div/div[1]'
    ).click()
    page.wait_for_load_state()
    pattern = r"downloadURL\s*:\s*'(https?://[^\']+)'"
    page_content = page.content()
    pdf_link = re.findall(pattern, page_content)[0]

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_link, pdf_path)
    return pdf_path


def samridhi_samaj(page: Page, context: BrowserContext, name:str, url:str):
    page.goto("https://samriddhasamaj.com/")
    # page.goto(url)
    page.wait_for_load_state()
    pdf_loc = "xpath=/html/body/div[6]/div[2]/div/div[1]/div/div[6]/div/div[3]/div/div/div[3]/div[1]/div/div/h3/a"
    page.locator(pdf_loc).click()
    page.wait_for_load_state()

    time.sleep(5)
    iframe = "xpath=/html/body/div[6]/div[2]/div/article/div[2]/div[1]/div/div[3]/iframe"
    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)

    if page.locator(iframe).is_visible():
        src = page.locator(iframe).get_attribute("src")
        pdf_url = (src.split("url=")[-1].split(".pdf")[0]).replace(
            "%3A", ":"
        ).replace("%2F", "/") + ".pdf"
        pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
        download_pdf(pdf_url, pdf_path)
        return pdf_path
    else:
        # (today_dir / name / "error.txt").write_text("PDF not found")
        raise FileNotFoundError("PDF not found")


def sanghu_news(page: Page, context: BrowserContext, name:str, url:str):
    sanghu_date = datetime.now().strftime("%d-%m-%Y")
    # sanghu_date = "06-01-2025"

    sanghu_news_url = f"https://sanghunews.com/epaper/{sanghu_date}"
    page.goto(sanghu_news_url)

    with page.expect_response(
        lambda response: ".pdf" in response.url
    ) as response_info:
        page.wait_for_load_state("networkidle")
        response = response_info.value
        pdf_url = response.url

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def sourya_dainik(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    with context.expect_page() as new_page_info:
        page.locator("//html/body/div[2]/div[1]").click()
    new_page = new_page_info.value
    new_page.wait_for_load_state()
    ele = new_page.locator('script[type="text/javascript"]').text_content()
    pattern = r"https:[a-zA-Z0-9\/\.\-]+[.]pdf"
    pdf_link = re.findall(pattern, ele)[0]
    response = requests.get(pdf_link)

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    open(pdf_path, "wb").write(response.content)
    return pdf_path


def yugaawhan_daily(page: Page, context: BrowserContext, name:str, url:str):
    page.goto(url)
    page.wait_for_load_state()

    page.locator(
        "xpath=/html/body/div[1]/div/div/div[1]/div/div/article[1]/div/div/header/div/h2/a"
    ).click()
    page.wait_for_load_state()

    with page.expect_response(
        lambda response: ".pdf" in response.url
    ) as response_info:
        # page.wait_for_load_state("networkidle")
        page.wait_for_load_state()
        response = response_info.value
        pdf_url = response.url

    pdf_dir = today_dir / name / "raw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    download_pdf(pdf_url, pdf_path)
    return pdf_path


def nepal_samachar(page: Page, context: BrowserContext, name:str, url:str):
    
    # context = browser.new_context(
    #     user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    #     viewport={"width": 1920, "height": 1080}
    # )
    # page = context.new_page()
    # print("Navigating to home page...")
    # page.goto(url)
    
    # # Define a filter for the PDF request
    # # We look for a URL ending in .pdf
    # def is_pdf(request):
    #     return request.url.endswith(".pdf")

    # print("Clicking issue and waiting for PDF network request...")

    # # 2. Start listening for the request BEFORE we click.
    # # This ensures we catch the request even if it happens instantly.
    # with page.expect_request(is_pdf, timeout=30000) as request_info:
    #     # Click the first issue
    #     page.locator(".col-md-4 > a").first.click()
        
    #     # Note: We don't need to wait for the UI to load or buttons to appear.
    #     # We only care about the background network call.

    # # 3. Get the URL from the captured request
    # pdf_url = request_info.value.url
    # print(f"SUCCESS! Found PDF URL: {pdf_url}")

    # context.close()
    # # browser.close()

    pdf_dir = today_dir / name / "raw"
    # pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = f"{pdf_dir}/{date}_{name}.pdf"
    # download_pdf(pdf_url, pdf_path)
    return pdf_path