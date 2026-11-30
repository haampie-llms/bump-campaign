import json, sys, time, urllib.request, urllib.parse, os
out = sys.argv[1]
UA = "spack-packages-version-survey/0.1"
start = ""
page = 0
while True:
    url = "https://repology.org/api/v1/projects/" + (urllib.parse.quote(start) + "/" if start else "") + "?inrepo=spack"
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            data = json.load(urllib.request.urlopen(req, timeout=120))
            break
        except Exception as e:
            print("retry", url, e, file=sys.stderr); time.sleep(10)
    else:
        sys.exit("failed " + url)
    with open(os.path.join(out, "page%03d.json" % page), "w") as f:
        json.dump(data, f)
    names = sorted(data)
    print(page, len(names), names[0] if names else None, names[-1] if names else None, flush=True)
    if len(names) < 2:
        break
    nxt = names[-1]
    if nxt == start:
        break
    start = nxt
    page += 1
    time.sleep(1.5)
