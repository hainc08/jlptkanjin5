"""Đọc / cập nhật câu trả lời xếp hạng độ tuổi (ageRatingDeclarations) qua App Store Connect API.

Chạy:  python3 asc_age_rating.py read  <bundle_id> [<bundle_id> ...]
       python3 asc_age_rating.py apply <answers.json>
Biến môi trường: ASC_KEY_ID, ASC_ISSUER_ID, ASC_KEY_P8_BASE64.
"""
import base64, json, os, sys, time
import jwt, requests

API = "https://api.appstoreconnect.apple.com"


def token():
    key = base64.b64decode(os.environ["ASC_KEY_P8_BASE64"].strip()).decode()
    now = int(time.time())
    return jwt.encode({"iss": os.environ["ASC_ISSUER_ID"], "iat": now, "exp": now + 1000,
                       "aud": "appstoreconnect-v1"}, key, algorithm="ES256",
                      headers={"kid": os.environ["ASC_KEY_ID"], "typ": "JWT"})


S = requests.Session()
S.headers["Authorization"] = "Bearer " + token()


def get(path, **params):
    r = S.get(API + path, params=params)
    if r.status_code >= 400:
        print("GET", path, r.status_code, r.text[:2000])
        r.raise_for_status()
    return r.json()


def app_by_bundle(bundle):
    d = get("/v1/apps", **{"filter[bundleId]": bundle})["data"]
    if not d:
        sys.exit(f"Không thấy app {bundle}")
    return d[0]


def read(bundles):
    for b in bundles:
        app = app_by_bundle(b)
        print("=" * 70)
        print("APP", b, app["id"], app["attributes"].get("name"))
        vers = get(f"/v1/apps/{app['id']}/appStoreVersions", **{"filter[platform]": "IOS", "limit": 5})["data"]
        for v in vers:
            a = v["attributes"]
            print("  VERSION", a.get("versionString"), a.get("appStoreState"), a.get("appVersionState"))
        try:
            subs = get(f"/v1/apps/{app['id']}/reviewSubmissions", **{"filter[platform]": "IOS", "limit": 3})["data"]
            for s in subs:
                print("  REVIEW_SUBMISSION", s["id"], s["attributes"].get("state"), s["attributes"].get("submittedDate"))
        except Exception as e:
            print("  reviewSubmissions error", e)
        infos = get(f"/v1/apps/{app['id']}/appInfos")["data"]
        for info in infos:
            ia = info["attributes"]
            print("  APPINFO", info["id"], "state=", ia.get("state"), "appStoreState=", ia.get("appStoreState"),
                  "ageRating=", ia.get("appStoreAgeRating"), "kids=", ia.get("kidsAgeBand"))
            try:
                dec = get(f"/v1/appInfos/{info['id']}/ageRatingDeclaration")["data"]
                print("  DECLARATION", dec["id"])
                print(json.dumps(dec["attributes"], indent=2, ensure_ascii=False, sort_keys=True))
            except Exception as e:
                print("  declaration error", e)


def apply(path):
    plan = json.load(open(path))
    for b, attrs in plan.items():
        app = app_by_bundle(b)
        infos = get(f"/v1/apps/{app['id']}/appInfos")["data"]
        for info in infos:
            dec = get(f"/v1/appInfos/{info['id']}/ageRatingDeclaration")["data"]
            body = {"data": {"type": "ageRatingDeclarations", "id": dec["id"], "attributes": attrs}}
            r = S.patch(API + f"/v1/ageRatingDeclarations/{dec['id']}", json=body)
            print("PATCH", b, info["id"], info["attributes"].get("state"), r.status_code)
            if r.status_code >= 400:
                print(r.text[:3000])
                # Thử lại với dạng chuỗi nếu Apple đòi kiểu enum thay vì true/false.
                alt = {k: ("NONE" if v is False else v) for k, v in attrs.items()}
                if alt != attrs:
                    body["data"]["attributes"] = alt
                    r = S.patch(API + f"/v1/ageRatingDeclarations/{dec['id']}", json=body)
                    print("PATCH (enum)", b, r.status_code)
                    if r.status_code >= 400:
                        print(r.text[:3000])
    print("--- đọc lại sau khi cập nhật")
    read(list(plan.keys()))


if __name__ == "__main__":
    if sys.argv[1] == "read":
        read(sys.argv[2:])
    elif sys.argv[1] == "apply":
        apply(sys.argv[2])
