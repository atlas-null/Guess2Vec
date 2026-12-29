"""Package Gen 5.4, benchmark prompts and separate model/author answer keys."""
import csv
import json
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
import numpy as np
from gensim.models import Word2Vec
from config import MODEL_DIR, TRAINING_DIR, EXPORT_DIR
from constellation_context import BUNDLE, OUT

SRC = TRAINING_DIR / "handoff54"
REVIEW = TRAINING_DIR / "benchmarks/constellation"


def read(path):
    return json.loads(path.read_text())


def save(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n")


def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def package(dest):
    for sub in ("data","alternative","prompts","answers","research","model"):
        (dest/sub).mkdir()
    base = MODEL_DIR / "agriculture/gen5.4"
    for filename in ("w2v.model","run.json","phrases.json"):
        shutil.copy(base/filename,dest/"model")
    for filename in ("members.json","key_sources.json","pos_counts.json","requirements.txt"):
        shutil.copy(BUNDLE/"model"/filename,dest/"model")
    game = read(EXPORT_DIR/"words.json")
    meta = read(EXPORT_DIR/"meta.json")
    keys = game["keys"]
    index = {k:i for i,k in enumerate(keys)}
    mystery = game["mystery"]
    shape = (len(mystery),len(keys))
    model = Word2Vec.load(str(base/"w2v.model"))
    sources = read(dest/"model/key_sources.json")
    vectors = model.wv.get_normed_vectors()
    V = vectors[[model.wv.key_to_index[k if k in sources[k] else sources[k][0]] for k in keys]]
    assert np.isfinite(V).all() and np.allclose(np.linalg.norm(V,axis=1),1)
    V.astype("<f4").tofile(dest/"data/vectors.bin")
    shutil.copy(EXPORT_DIR/"words.json",dest/"data")
    def matrix(name,dtype="<f4"):
        return np.fromfile(OUT/(name+".bin"),dtype=dtype).reshape(shape)
    semantic = matrix("gen5.4","<f8")
    blend = (matrix("sentence").astype(float)+matrix("paragraph"))/2
    mats = {"shipped51":np.fromfile(EXPORT_DIR/"scores.bin",dtype="<f4").reshape(shape)}
    min_hub=(1-meta["score_ceiling"])/.065
    for weight,folder,label in [(.65,"data","blend65"),(.80,"alternative","blend80")]:
        ceiling=1-(1-weight)*.1*min_hub
        S = (((1-weight)*semantic+weight*blend)/ceiling).astype("<f4")
        S[np.arange(len(mystery)),mystery] = 1
        assert np.isfinite(S).all() and S.max()==1
        mats[label]=S
        S.tofile(dest/folder/"scores.bin")
        save(dest/folder/"meta.json",dict(meta,score_ceiling=ceiling,run_id="constellation-5.4-"+label,data_version=7,
            direction="Gen 5.4 unit vector cosine",rules={**meta["rules"],"answer_pool":"Frozen Gen 5.1 game vocabulary"},
            score=f"({1-weight:.2f}*(cosine - 0.10*hub) + {weight/2:g}*sentence + {weight/2:g}*paragraph) / score_ceiling; self=1"))
    prompts,answers=[],[]
    for q in rows(REVIEW/"key.csv"):
        code,task,word,a,b,expect = q.values()
        prompts.append(dict(id=code,task=task,word=word,A=a,B=b or None))
        record=dict(id=code,expected=expect[0] if b else int(expect.split()[1]))
        for label,S in mats.items():
            def col(anchor):
                return S[mystery.index(index[anchor])]
            if b:
                margin=float(col(a)[index[word]])-float(col(b)[index[word]])
                record[label]=dict(choice="A" if margin>0 else "B" if margin<0 else "tie",margin=margin)
            else:
                row=col(word)
                record[label]=dict(rank=int((row>=row[index[a]]).sum())-1)
        answers.append(record)
    for label,expected in [("shipped51",104),("blend65",123),("blend80",124)]:
        assert sum(x[label]["rank"]<=x["expected"] if "rank" in x[label] else
                   x[label]["choice"]==x["expected"] for x in answers)==expected
    for label,weight in [("blend65","0.65"),("blend80","0.8")]:
        reference=[r for r in rows(OUT/"extended_cases.csv") if r["model"]=="gen5.4"
                   and r["unit"]=="blend" and r["context"]==weight]
        for r,q,a in zip(reference,prompts,answers,strict=True):
            value=a[label]
            actual=value["rank"] if "rank" in value else value["margin"]*(1 if a["expected"]=="A" else -1)
            assert q["word"]==r["anchor_or_word"] and abs(actual-float(r["rank_or_margin"]))<1e-6
    save(dest/"prompts/questions.json",prompts)
    save(dest/"answers/questions.json",answers)
    subprocess.run(["node",SRC/"positions.mjs",dest],check=True)
    boards=read(dest/"prompts/rounds.json")
    results=read(dest/"answers/rounds.json")
    estimates=[line.split() for line in (SRC/"estimates.txt").read_text().splitlines() if line and not line.startswith("#")]
    fixed=rows(OUT/"blind_placements.csv")
    assert len(fixed)==300 and len(answers)==140
    for board,result,line in zip(boards,results,estimates,strict=True):
        assert board["id"]==result["id"]==int(line[0])
        for j,(item,raw) in enumerate(zip(result["placements"],line[1:],strict=True)):
            ref=fixed[5*board["id"]+j]
            assert item["word"]==ref["word"]
            assert [v or "" for axis in board["axes"] for v in axis.values()]==list(ref.values())[2:8]
            xyz=[int(v)/10 for v in raw.rstrip("?").split(",")]
            assert len(xyz)==3 and np.linalg.norm(xyz)<=1 and (not board["half"] or xyz[2]>=0)
            item.update(expected=xyz,lowConfidence=raw.endswith("?"))
    with (dest/"answers/placements.csv").open("w",newline="") as f:
        writer=csv.writer(f)
        labels=["expected","shipped51","blend65","blend80","player"]
        writer.writerow(list(fixed[0])[:9]+["lowConfidence"]+[f"{label}_{axis}" for label in labels for axis in "xyz"])
        for result in results:
            for j,item in enumerate(result["placements"]):
                writer.writerow(list(fixed[5*result["id"]+j].values())[:9]+[item["lowConfidence"]]+
                                [x for label in labels[:-1] for x in item[label]]+["","",""])
    save(dest/"answers/rounds.json",results)
    save(dest/"prompts/rounds.json",boards)
    for name in ("blind.csv","README.md"):
        shutil.copy(REVIEW/name,dest/"prompts")
    shutil.copy(OUT/"blind_placements.csv",dest/"prompts")
    for name in ("key.csv","expected.md"):
        shutil.copy(REVIEW/name,dest/"answers")
    shutil.copy(REVIEW/"results.csv",dest/"research")
    for name in ("cases.csv","extended_cases.csv","sentence.bin","paragraph.bin","gen5.4.bin"):
        shutil.copy(OUT/name,dest/"research")
    shutil.copy(SRC/"README.md",dest)


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as temp:
        package(Path(temp))
        path=shutil.make_archive(str(MODEL_DIR/"agriculture/constellation-5.4"),"zip",temp)
        with zipfile.ZipFile(path) as z:
            assert z.testzip() is None
        print(path)
