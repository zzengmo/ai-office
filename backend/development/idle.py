"""Tuning for the original idle adventure."""
import re
from fastapi import HTTPException


def settings(topic,request,previous):
    result = dict(boss=5,speed=1,gold=1,level="normal")
    if previous:
        result.update(previous)
    text=request or topic
    found=False
    for key,pattern,start,end in [
        ("boss",r"(\d+)\s*(?:층|단계|스테이지)\s*마다\s*(?:보스|대장)",2,20),
        ("speed",r"(?:공격|전투|속도)(?:\s*속도)?\s*(\d+)배",1,5),
        ("gold",r"(?:골드|보상|금화)\s*(\d+)배",1,10)]:
        match=re.search(pattern,text)
        if match:
            found=True
            value=int(match[1])
            if not start<=value<=end:
                raise HTTPException(422,f"설정 범위는 {start}~{end}입니다.")
            result[key]=value
    for pattern,level in [("쉬움|쉽게|쉬운","easy"),("어려움|어렵게|어려운","hard"),("보통","normal")]:
        if re.search(pattern,text):
            result["level"]=level
            found=True
    if request and not found:
        raise HTTPException(422,"전투 속도 1~5배, 골드 1~10배, 2~20층마다 보스, 쉬움·보통·어려움을 지정하세요.")
    return result
