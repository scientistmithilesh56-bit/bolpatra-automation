import asyncio
import json
import os
import re
import textwrap
from datetime import datetime
from pathlib import Path
from typing import List, Literal, Optional

import openai
import pandas as pd
import requests
from pydantic import BaseModel

from worker.routers.database import update_notice_core

data_dir = Path("/data")

# Configure logging
date = datetime.now().strftime("%Y-%m-%d")


MODEL = os.getenv("MODEL")
MODEL = "openai/gpt-5-nano"
API_KEY = os.getenv("MODEL_API_KEY")
MODEL_BASE_URL = os.getenv("MODEL_BASE_URL")

if not all([MODEL, API_KEY]):
    raise "Model paramter missing"


N8N_BASE_URL = "http://n8n:5678/webhook"


project_category = requests.get(f"{N8N_BASE_URL}/project-category").json()
project_category_df = pd.DataFrame(project_category)

notice_category = requests.get(f"{N8N_BASE_URL}/notice-category").json()
notice_category_df = pd.DataFrame(notice_category)

# organization_category = requests.get(f"{N8N_BASE_URL}/organization-category").json()
# organization_category_df = pd.DataFrame(organization_category)

estimated_cost = requests.get(f"{N8N_BASE_URL}/estimated-cost").json()
estimated_cost_df = pd.DataFrame(estimated_cost)
estimated_cost_df = estimated_cost_df.sort_values(by="bidfee", ascending=True)


ProjectCategory_Sch = Literal[*((project_category_df["label"]).to_list())]
NoticeCategory_Sch = Literal[*((notice_category_df["label"]).to_list())]
BidFee_Sch = Literal[*((estimated_cost_df["bidfee"]).to_list())]

# OrganizationCategory_Sch = Literal[
#     *((organization_category_df["label"]).to_list())
# ]




class Work(BaseModel):
    tender_number: str
    work_awarded: str
    price: float


class NoticeData(BaseModel):
    public_entity_name: str
    # organization_category: OrganizationCategory_Sch
    district: str
    notice_category: NoticeCategory_Sch
    project_categories: List[ProjectCategory_Sch]
    work_locations: List[str] = []
    bidfee: List[BidFee_Sch] = []
    # publishing_date: Optional[str] = None
    submission_date: Optional[str] = None
    works: List[Work] = []


class Notice(BaseModel):
    NoticeInfo: Optional[NoticeData] = None

# print(ProjectCategory_Sch)
# exit(1)


if MODEL_BASE_URL:
    client = openai.Client(
        api_key=API_KEY,
        base_url=MODEL_BASE_URL,
    )
else:
    client = openai.Client(
        api_key=API_KEY,
    )


system_prompt = """\
You are intelligent AI assistant, and you will perform your task with perfection.

Todays Date (Publishing Date) : {today} A.D

**Task: Analyze the Text**

You are provided with text data and before you start, you need to follow following steps.
Step 1: If the given text is in Nepali or any langauage other than English, first you need to translate to English.
Step 2: Analyze the given notice text and extract following informations:
```
1. Public Entity Name
2. District
3. Notice Category
4. Project Categories
5. Work Location
6. Bid Fee
7. Submiission Date
8. Works
8.1. Tender Number
8.2. Work_Awarded
8.3. Price
```

Here is more detail about each fields:
1. Public Entity Name: Only the name of company which is publishing the notice just name only.
2. District: In which district of Nepal where publishing entity is located.
3. Notice Categories: The type of notice. Classify based on following table
| Title                         | Detail
|-------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Tender / Quotation            | Tender, Bolpatra, Invitation for Bids, Sealbandi, Bids, बोलपत्र, सीलबन्दी, शिलबन्दी, Sealed, Electronic Bids, Online Bids, E-Bidding, E-Tender, Quotation, Darbhaupatra, दरभाउपत्र, दररेट, दरभाऊपत्र, दरभाउ, दरभाऊ                                                                                                                                    |
| EOI                           | EOI, Expression of Interest, Request for Interest, REOI
| RFP                           | RFP, Request for Proposal
| Auction                       | Auction, Lilam Bikri, लिलाम
| Amendment                     | Amendment, Sansodhan, Correction, संशोधन, सुधार, भूलसुधार, भूल सुधार, सच्याइएको, Addendum
| Opening of Financial Proposal | Opening of Financial Proposal, Arthik Prastaw Kholne, आर्थिक प्रस्ताव खोल्ने, प्राविधिक प्रस्ताव स्वीकृति
| Result                        | Result, Letter of Intent, LOI, Aashyapatra, Letter of Acceptance (LOA), Award, Notice of Intent, आशयपत्र, आर्थिक प्रस्ताव स्वीकृति
| Notice                        | Cancel, Cancellation Notice, रद्द, IEE, टोड्ने, नटोड्ने, Initial Environmental Examination
| Enlistment / Standing List    | Enlistment, Standing List, सूचीकरण, सूचीकृत, सूची, सूची दर्ता, Vendor Listing, प्रारम्भिक वातावरणीय परीक्षा, प्रारम्भिक वातावरणीय परिक्षण, सम्झौता रद्द

4. Project Category: The catorory of project for which notice is published.
5. Work Locations: Based on this notice, in which districts of Nepal actual work need to be done. i.e only unique district names.
6. Bid Fee: If mention in notice what is the amount for bidding also some time knows as document fee. If there are multiple then get unique fees.
    Some ntoice might not explicitely mention bid fee but provides estimated cost, in such case refer following data to get bid fee where label is range of estimated cost:
    <<estimated_cost_table>>

7. Submiission Date: If mention in notice when should application should be submitted.
    - If given in BS you need to convert it to AD.
    - Sometimes it is give as number of days after the notice have published, in such case calculate submission date to AD.
    - If today is 2024-01-01 and it mentioned to submit after 7 days than submission date should be 2024-01-07, here is publishing date is also counted as 1 day.
    - MUST BE in format: "YYYY-MM-DD"

8. Works: This usually appear when notice category is either "Tender / Quotation" or "Result"
    8.1: Tender Number: tender number will be mention in given data
    8.2: Work_Awarded: Here goes either work detaild or award details based on notice category.
     - If notice is "Tender / Quotation" then mention about work
     - If notice is "Result" then mention name and address of company for which work is awarded.
    8.3. Price: It is price/cost also mention in given data.

Note:
- You may need to translate some information in English if it is not in English.
- Do NOT make any assumption, if any information not found then you can make it None if optional

Response in JSON format
"""
estimated_cost_tbl = estimated_cost_df.loc[:, ("label", "bidfee")].to_markdown(
    index=False
)
system_prompt = system_prompt.replace(
    "<<estimated_cost_table>>", textwrap.indent(estimated_cost_tbl, "\t")
)


# print(system_prompt)
# exit(1)

mock_response = """
{
  "NoticeInfo": {
    "public_entity_name": "CIVIL AVIATION AUTHORITY OF NEPAL",
    "district": "Kathmandu",
    "notice_category": "Tender/Quotation",
    "project_categories": [
      "Cleaning",
      "Building / Shelter Construction",
      "Waste Material / Scrap",
      "Roadways",
      "Painting"
    ],
    "work_locations": [
      "Kathmandu"
    ],
    "bidfee": [
      10000,
      5000
    ],
    "submission_date": "2026-01-05",
    "works": [
      {
        "tender_number": "TACAO/CED/ Cleaning/106/082-83",
        "work_awarded": "Cleaning and Maintaining International Terminal Building and Other Building Complexes Including Solid Waste Management at TIA.",
        "price": 143000000.0
      },
      {
        "tender_number": "TIACAO/CED/ D-Patch/07/082-83",
        "work_awarded": "Deep Patching works at Runway, and Taxiway at TIA. (New)",
        "price": 60000000.0
      },
      {
        "tender_number": "TIACAO/CED/BAY/08/082-83",
        "work_awarded": "Re-marking of 11/10 and Taxiway, and associated works at TIA.",
        "price": 132000000.0
      }
    ]
  }
}
"""
# mock_response = json.loads(mock_response)
# mock_response = Notice(**mock_response)

# mock_response = Notice(NoticeInfo=None)
# print(mock_response)


def call_model(text, today):
    response = client.chat.completions.parse(
        model=MODEL,
        messages=[
            {"role": "system", "content": system_prompt.format(today=today)},
            {"role": "user", "content": text},
        ],
        response_format=Notice,
    )
    response = response.choices[0].message.parsed
    return response


def extract_details(json_data: dict):
    text = json_data.get("ocr_text", None)

    if not text:
        return

    today = json_data.get(
        "processing_date", datetime.now().strftime("%Y-%m-%d")
    )
    today = today.split("T")[0]
    response = call_model(text, today)

    if not response:
        print("Returning None")
        return
    
    if not response.NoticeInfo:
        print("Returning None")
        return

    response = response.NoticeInfo

    notice = {"id": json_data["id"]}
    
    notice["public_entity_name"] = response.public_entity_name
    
    # notice["publishing_date"] = (
    #     response.publishing_date if response.publishing_date else today
    # )
    notice["publishing_date"] = today

    if response.submission_date:
        if re.match(r"^\d{4}-\d{2}-\d{2}$", response.submission_date):
            notice["submission_date"] = response.submission_date
        else:
            notice["submission_date"] = None
    else:
        notice["submission_date"] = None

    # notice["submission_date"] = (
    #     response.publishing_date if response.publishing_date else None
    # )
    
    notice["project_category"] = (
        project_category_df[
            project_category_df["label"].isin(response.project_categories)
        ]
    ).to_json(orient="records")
    notice["work_locations"] = response.work_locations
    notice["notice_category"] = next(
        iter(
            notice_category_df.loc[
                notice_category_df.label == response.notice_category, "id"
            ]
        ),
        None,
    )
    notice["bidfee"] = estimated_cost_df[
        estimated_cost_df["bidfee"].isin(response.bidfee)
    ]["id"].to_list()

    notice["district"] = response.district

    notice["works"] = response.model_dump().get("works", [])

    try:
        asyncio.run(update_notice_core(notice))
        # requests.post("", json=notice).raise_for_status()
    except:
        print("Unable to update notice")

    return notice


if __name__ == "__main__":
    data = """(सूचना प्रकाशित मितिः 2052/05/95)
    यस प्रादेशिक निर्देशनालयबाट मिति २०८२/०७/२६ गतेको गोरखापत्र राष्ट्रिय दैनिकमा प्रकाशित दरमाउपत्रको सूचना
    बमोजिम म्यादभित्र प्राप्त भएको तपसिलमा उल्लेखित दरभाउपत्र दाताको दरभाउपत्र न्यूनतम मूल्याङ्कित सारभूत

    रूपमा प्रमावग्राही मई स्वीकृतिका लागि छनोट भएको हुँदा यस कम्पनीको आर्थिक विनियमावली २०७१ को विनियम
    ५६(२) को प्रयोजनार्थ सम्बन्धित सबै दरमाउपत्रदाताहरूलाई जानकारीको लागि यो सूचना प्रकाशित गरिएको छ।

    तपसिलः
    सि. ति दरभाउपत्र दाताको कबोल अंक
    | दरभाउपत्र नं. | निर्माण कार्यको नाम स्थान
    नं. नाम र ठेगाना (स्‌.अ.करसमेत)
    NDCL/PD- , Modular ‘NT ; M/S Taaj
    Birgunj/SQ- ype Counter Birgunj, Construction, eG URACIL
    A 01/2082-83 Construction and | Counter | Jagarnathpur-04, poe
    Partition Works Building Parsa

    नेपाल टेलिकम
    प्रादेशिक कार्यालय, मधेश प्रदेश
    श्रीपुर, वीरगञ्ज पर्सा
    """

    data_ = """
    CIVIL AVIATION AUT HORITY OF NEPAL oneness,
    TRIBHUVAN INTERNATIONAL AIRPORT CIVIL AVIATION OFFICE Ext: 2504, 2144, 2145

    Fax No: +977-1-4113180

    CIVIL ENGINEERING DIVISION Website: caanepal.gov.np

    Date of Publication: 2082/08/18 BS (2025/12/04 AD) Tribhuvan International Airport

    INVITATION OF ONLINE BID (S)

    Civil Aviation Authority of Nepal (CAAN), Trubhuvan International Airport Civil Aviation Office (TIACAO), Civil Engineering Division (CED) invites
    online bid(s) from all eligible Nepalese bidder for the following bid (s):
    Contract
    5. . is Procurement थि E-Bi Qualification / Bid Security Bidding
    N. Nameiol:Contract Tdendfication Method Deadlines of E-Bid Estimated Amount Amount Document Fee
    jC leanane Mamnainitie SUBMISSION: Date: 2026 |AAT: NRs
    International Terminal T 'PMO-Works- क 143,000,000.00 &
    नाकले TACAO/ JAN 05, Time: 12:00 Hours : au NRs 11,300.00
    Building and Other ५ |NCB: 1S2E T E Experience of Similar NRs. :

    1 शक CED/ Cleaning |,,., |. ST & OPENING: Date: & (Including 13%
    Building Complexes 106/082-83 Bidding 2026 JAN 05. Time: 12:30 Size and Nature: NRs 2,800,000.00 VAT)
    Including Solid Waste rocedure T J a 57,000,000.00

    वा Hours NST
    Management at TIA.
    PMO-Works- SUBMISSION: Date: 2026 |AAT: NRs
    Deep Patching works at |TIACAO/ NCB: 152: ~  |JAN 05, Time: 12:00 Hours |60,000,000.00 & NRs NRs 5,650

    2 |Runway, and Taxiway at |CED/ D-Patch Bidding ST & OPENING: Date: {Experience of Similar 1.200. 000 00 (Including 13%

    TIA. (New) /07/082-83 छु हक 2026 JAN 05, Time: 12:30 |Size and Nature: NRs a VAT)
    BORA Ure Hours NST 16,000,000.00

    E | 7 SUBMISSION: Date: 2026 |AAT: NRs

    Seine ae oie ia TIACAO/ a JAN 05, Time: 12:00 Hours |132,000,000.00 & पर NRs 11,300.00

    3 lie ena 1110 and (CED/BAY एकाई ST & OPENING: Date: [Experience of Similar 3000000.00 | (Including 13%

    econ aw ks at TIA, |/08/082-83 ced 2026 JAN 05, Time: 12:30 |Size and Nature: NRs iii VAT)
    ssociated Works at छ rocedure Hours NST 53,000,000.00
    Bank Details for Bid Document Fee: Name of the Bank: Rastriya Banijya Bank Ltd., Name of the Office: Tribhuvan International Airport Civil Aviation
    Office, Gauchar, Account no: 1690100000011006. For more details, Interested bidders may visit http://www.bolpatra.gov.np/egp. Bidders are require
    to follow the electronic bid submission procedure as specified in eGP System Operating Guideline 2080 and User manuals issued by PPMO which are
    available in e-GP system. Amendment (if any) will be issued on e-GP system.
    """

    data_ = """\
    प्रदेश सरकार
    उद्योग, कृषि तथा सहकारी मन्त्रालय

    समस्याग्रस्त सहकारी व्यवस्थापन समितिको कार्यालय
    कोशी प्रदेश, बिराटनगर
    सूचना प्रकाशित मिति: 2052/05/95
    प्रदेश सहकारी ऐन २०७६ को दफा SY को उपदफा २ बमोजिम समस्याग्रस्त घोषित अम्बे-कोशी बचत तथा ET
    सहकारी संस्था लि. इटहरी-६ सुनसरीका TST सो संस्थाबाट लिनुभएको त्रद्घण रकमको सावाँ र व्याज बुझाउन
    विभिन्न मितिमा ३५ दिने र २१ दिने सार्वजनिक सूचना प्रकाशित गर्दा समेत त्रद्घण चुक्ता गर्न नआउने क्रणी/शेयर
    सदस्यहरूलाई पुनः यो सूचना प्रकाशित गरिएको छ । | FEM नतिर्ने क्रणीहरूलाई असुलीका लागि थप प्रक्रिया अवलम्बन
    गरी क्रणको साँवा ब्याज असुल उपर गरिनेछ | साथै तपसिलका क्रणीहरूले निम्न जग्गा घितो राखी aa लिएको
    देखिएको हुँदा यो सूचना प्रकाशित भएको मितिले ३५ दिन भित्र क्रण चुक्ता गर्न आउनु होला | उक्त सो अवधिमा पनि
    तरण चुक्ता नगरेमा यस संस्थालाई बुझाउन बाँकी साँवा ब्याज समेत उल्लेख गरी लिलामी सूचना प्रकाशन गरी घितो
    रहेको जग्गा लिलाम गरी क्रणको साँवा ब्याज असुलउपर गरिने हुँदा लिलामी प्रक्रियाबाट यहाँको इज्जत प्रतिष्ठामा
    कुनै आँच आउन गएमा यो कार्यालय जिम्मेवार नहुने व्यहोरा समेत यसै सूचनाबाट जानकारी गराइन्छ |
    तपसिलः
    १) सावित्री देवी मलाहाः सुनसरी इटहरी उपमहानगरपालिका वडा नं ८क, कि.नं. १०६०, क्षेत्रफल ०-०-६.५-० बिघा (११०.६ व.मि)
    २) चन्द्र माया दाहाल: सुनसरी भरौल नक्सा सिट नं.९ख, कि.नं. ५१८, क्षेत्रफल ०-०-१९-० बिघा (३२१.७१ व.मि)
    ३) सबिता खड्का: सुनसरी पकली नक्सा सिट नं «क, कि.नं. १२९५, क्षेत्रफल ०-०-६-० बिघा (१०१.५९ व.मि)
    ४) टंक प्रसाद पौडेल: टुलारी, नक्सा सिट नं.३ग, कि.नं. ५१५, क्षेत्रफल ०-०-१९-० बिघा (३२१.७१ व.मि)
    १) अनिता कुमारी लिम्बु: सुन्दरहरैचा नक्सा सिट नं. मृगौलिया Be, कि.नं. ९२, क्षेत्रफल ०-२०-२०-४ बिघा (व.मि)
    ६) राम कुमार US: सुनसरी ईटहरी नक्सा सिट नं. SAR Be, कि.नं. ४२१, क्षेत्रफल ०-०-११-० बिघा (१८६.२५ व.मि)
    ७) हरी प्रसाद दाहाल: सुनसरी नक्सा सिट नं. सिंगिया ८ग, कि.नं. ५१४, क्षेत्रफल ०-०-७-० बिघा (७४५.०१ व.मि
    """

    # response = call_model(data, date="2025-12-24")
    response = extract_details({"ocr_text": data, "date": "2025-12-24", "id": "sa89f7sdf98sadf"})
    print(response)
    # print(response.model_dump_json(indent=2))
