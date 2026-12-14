import os,json,requests
from engine import domain_name

def reputation(domain):
    domain=domain_name(domain)
    records=[]; errors=[]
    providers=[
        ("VirusTotal","VT_API_KEY","https://www.virustotal.com/api/v3/domains/"+domain,lambda k:{"x-apikey":k}),
        ("AlienVault OTX","OTX_API_KEY","https://otx.alienvault.com/api/v1/indicators/domain/"+domain+"/general",lambda k:{"X-OTX-API-KEY":k})
    ]
    for name,key,url,headers in providers:
        token=os.getenv(key)
        if not token:
            errors.append(name+": configure "+key)
            continue
        try:
            r=requests.get(url,headers=headers(token),timeout=15,allow_redirects=False)
            r.raise_for_status()
            data=r.json()
            if name=="VirusTotal":
                attrs=data.get("data",{}).get("attributes",{})
                selected={k:attrs[k] for k in ("last_analysis_stats","reputation","last_analysis_date") if k in attrs}
            else:
                selected={"pulse_count":data.get("pulse_info",{}).get("count"),"indicator":domain}
            records.append((url,domain,name+" reputation",json.dumps(selected,sort_keys=True),json.dumps(selected,sort_keys=True)))
        except (requests.RequestException,ValueError,TypeError):
            errors.append(name+": provider request failed")
    return records,errors
