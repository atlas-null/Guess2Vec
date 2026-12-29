"""Build the pre-fit General 1 extension without reading model scores."""
import csv
import random
from config import TRAINING_DIR

BASE = TRAINING_DIR/"benchmarks/general1"


def write_csv(base,name,fields,rows):
    with (base/(name+".csv")).open("w",newline="") as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow(fields.split())
        w.writerows(rows)


def main(base=BASE, prefixes=("X","N","Y")):
    def write(name,fields,rows):
        write_csv(base,name,fields,rows)
    q,n,bid = prefixes
    rng = random.Random(42)
    questions = []
    for line in (base/"themes.txt").read_text().splitlines():
        split,theme,*cases = line.split("|")
        if len(cases)!=8:
            raise ValueError(theme)
        for i,s in enumerate(cases):
            word,a,*rest=s.split()
            task="similarity" if i<2 else "association" if i<6 else "direction"
            expected="20" if i<2 else "30" if i<6 else "A" if i==6 else "review"
            b=rest[0] if rest else ""
            if b and rng.randrange(2):
                a,b=b,a
                if i==6:
                    expected="B"
            questions.append([split,theme,task,word,a,b,expected])
    for line in (base/"phrases.txt").read_text().splitlines():
        split,theme,*pairs = line.split("|")
        for pair in pairs:
            word,a,b=pair.split()
            if rng.randrange(2):
                a,b,answer=b,a,"B"
            else:
                answer="A"
            questions.append([split,"phrase_"+theme,"direction",word,a,b,answer])
    rng.shuffle(questions)
    key=[[f"{q}{i:03}",*r] for i,r in enumerate(questions,1)]
    write("key","id split theme task word A B expected",key)
    write("blind","id task word A B response confidence notes",
          [[r[0],*r[3:7],"","",""] for r in key])
    new=[]
    for line in (base/"new_terms.txt").read_text().splitlines():
        stage,*pairs=line.split("|")
        for i,pair in enumerate(pairs,1):
            word,partner=pair.split()
            new.append([f"{n}{stage}{i:02}","probe",stage,"association",word,partner,"","30"])
    write("new","id split theme task word A B expected",new)
    rng.shuffle(new)
    write("blind_new","id task word A B response confidence notes",
          [[r[0],*r[3:7],"","",""] for r in new])
    boards=[]
    for i,line in enumerate((base/"boards.txt").read_text().splitlines(),1):
        split,theme,mode,axes,words=line.split("|")
        for j,w in enumerate(words.split(),1):
            boards.append([f"{bid}{i:02}-{j}",split,theme,mode,*axes.replace("-","_").split(),w])
    for r in boards:
        if r[8]=="_":
            r[8]=""
    fields="mode x_minus x_plus y_minus y_plus z_minus z_plus word"
    write("boards","id split theme "+fields,boards)
    write("blind_placements","id "+fields+" x y z notes",[[r[0],*r[3:],"","","",""] for r in boards])


if __name__=="__main__":
    main()
