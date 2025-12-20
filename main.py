import requests
import pandas as pd
import datetime
import gspread
from df2gspread import df2gspread as d2g
from oauth2client.service_account import ServiceAccountCredentials

df_list = []

url = "https://search.mudah.my/v1/search/"

querystring = {"category":"1040","from":"0","limit":"40","o":"1","price":"15000","type":"sell"}

response = requests.request("GET", url, params=querystring)

data = response.json()

results = int(data.get('meta').get('total-results'))

counter = 0

for i in range(0,(results//200)+10):
    print(i)
    querystring = {"category":"1040","from":str(counter),"limit":str(200),"o":str(i),"price":"15000","type":"sell"}
    response = requests.request("GET", url, params=querystring)
    data = response.json()
    for bike in data.get('data'): 
        web_scraper_start_url = 'https://www.mudah.my/malaysia/motorcycles-for-sale?price=15000'
        description = bike.get('attributes').get('subject')
        price = bike.get('attributes').get('price')
        condition = bike.get('attributes').get('condition_name')
        img_src = 'https://img.rnudah.com/images' + bike.get('attributes').get('image')
        brand = bike.get('attributes').get('motorcycle_make_name')
        model = bike.get('attributes').get('motorcycle_model_name')
        year = bike.get('attributes').get('manufactured_year')
        date_posted = bike.get('attributes').get('orig_date')
        location = bike.get('attributes').get('region_name') + '-' + bike.get('attributes').get('subarea_name')
        listID = bike.get('attributes').get('list_id')
        Date_scraped = datetime.date.today()
        x = '+'.join([x for x in description.split(' ')])
        listing_title_href = 'https://www.mudah.my/''-' + str(listID) + '.htm'

        df_list.append({
            'web-scraper-start-url' : web_scraper_start_url,
            'listing title-href' : listing_title_href,
            'description' : description,
            'price' : price,
            'condition' : condition,
            'image-src' : img_src,
            'brand' : brand,
            'model' : model,
            'year' : year,
            'date posted' : date_posted,
            'location' : location,
            'listID' : listID,
            'Date scraped' : Date_scraped
        })
    counter = counter + 199
df = pd.DataFrame(df_list)
# df.drop_duplicates(inplace=True)
df.to_excel('Sample.xlsx',index=False)
scope = ["https://spreadsheets.google.com/feeds",'https://www.googleapis.com/auth/spreadsheets',"https://www.googleapis.com/auth/drive.file","https://www.googleapis.com/auth/drive"]
creds = ServiceAccountCredentials.from_json_keyfile_name("pnet-334618-56dc85a2d6db.json",scope)
client = gspread.authorize(creds)
spreadsheet_key = '15Jy2Gr6AkKBIcmseX6XVdHrFmM2XhnERdVffIOcN9PI'
wks_name = 'Sheet1'
d2g.upload(df, spreadsheet_key, wks_name, credentials=creds, row_names=False)

   


