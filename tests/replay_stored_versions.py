"""Port applicable run-store fault cases to synthetic versioned projects."""

import ast
import hashlib

SOURCE = "tests/test_run_store.py"
SHA256 = "e200055dbaa090842f3df2a768e2ac96c513b9b0adf89cbb79b329327072796d"
RELATED = (
    "swap",
    "result-only",
    "archive-only",
    "title",
    "digest",
    "invalid-json",
    "duplicate-key",
    "invalid-zip",
    "rows",
    "metrics",
    "statistics",
    "missing",
    "content",
    "inputs",
    "plan",
)
OUTSIDE = (
    "plan_id",
    "mode",
    "stamp",
    "status",
    "preview",
    "headers",
    "quality",
    "row_count",
    "extra",
    "duplicate",
    "manifest",
    "agent",
    "member-size",
    "missing-declaration",
    "method",
    "review-files",
    "sample-status",
)
COMMIT = ("archive", "result", "title", "skip")


def mapping(names: tuple[str, ...]) -> tuple[str, ...]:
    if len(names) != len(set(names)) or set(names) != set(RELATED + OUTSIDE):
        raise ValueError("作业核对的故障范围发生变化")
    return tuple(k for k in names if k in RELATED)


def generate(data: bytes) -> str:
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("归档测试摘要不符")
    tree = ast.parse(data.decode("utf-8-sig"))

    def names(name: str) -> tuple[str, ...]:
        fn = next(item for item in tree.body if isinstance(item, ast.FunctionDef) and item.name == name)
        (decorator,) = fn.decorator_list
        if not isinstance(decorator, ast.Call) or ast.literal_eval(decorator.args[0]) != "fault":
            raise ValueError("作业测试结构不符")
        return tuple(ast.literal_eval(decorator.args[1]))

    cases = mapping(names("test_mismatch_stops_detail_export_and_reuse"))
    rollback = names("test_commit_rechecks_persisted_row_and_rolls_back")
    if rollback != COMMIT:
        raise ValueError("作业回滚场景不符")
    return f"FAULTS={cases!r}\nROLLBACK={rollback!r}\n" + SCENARIOS


SCENARIOS = """
from contextlib import closing

from sa_spec.models import Issue
from sa_tools.project import ProjectRef
from sa_tools.registry import execute
from sa_agent.work import Service
from test_change import pair
from test_lineage import run
from test_project_commit import install_fault,restore,snapshot,start
from test_layer_binding import history


@pytest.mark.parametrize("fault",FAULTS)
def test_archived_mismatch_scenarios(tmp_path,fault):
    project,key=history(tmp_path,"change")
    if fault=="inputs":
        independent=run(Service(project),key,"比较两期影像，第1波段，阈值3",pair())
        assert independent["current"]["version"]==3
    sibling=3 if fault=="inputs" else 2
    other=project.raster(key,sibling,archive=True)
    assert project.raster(key,1,archive=True)!=other
    with closing(project.connect()) as db,db:
        raw,batch=db.execute("SELECT result,dataset FROM versions WHERE num=1").fetchone()
        data=json.loads(raw)
        original=data["rasterId"]
        if fault in ("swap","result-only"):
            raw=db.execute("SELECT result FROM versions WHERE num=2").fetchone()[0]
            if fault=="result-only":
                replacement=json.loads(raw)
                replacement["rasterId"]=original
                raw=json.dumps(replacement)
        elif fault=="invalid-json":
            raw='{"broken":'
        elif fault=="duplicate-key":
            raw='{"metrics":0,'+raw[1:]
        elif fault=="inputs":
            db.execute("UPDATE source_hashes SET sources='[]' WHERE id=?",(batch,))
        elif fault=="missing":
            db.execute("DELETE FROM rasters WHERE sha256=?",(original,))
        elif fault in ("archive-only","invalid-zip","content"):
            payload=db.execute("SELECT content FROM rasters WHERE sha256=?",(original,)).fetchone()[0]
            changed={"archive-only":other,"invalid-zip":b"bad","content":payload[:-1]+bytes([payload[-1]^1])}
            db.execute("UPDATE rasters SET content=? WHERE sha256=?",(changed[fault],original))
        else:
            if fault=="title": data["query"]["title"]="other"
            elif fault=="digest": data["rasterId"]="0"*64
            elif fault=="rows": data["validity"]["rows"]=[]
            elif fault=="metrics": data["metrics"]=[]
            elif fault=="statistics": data["stats"]={}
            elif fault=="plan": data["query"]["threshold"]=999
            else: raise AssertionError(fault)
            raw=json.dumps(data)
        db.execute("UPDATE versions SET result=? WHERE num=1",(raw,))

    broken=snapshot(project)
    with pytest.raises(Issue,match="integrity"):
        project.read(key,1,review=True)
    ref=ProjectRef(project.path,key)
    for command in ("project.audit","project.lineage"):
        assert execute(command,{},[],workspace=ref).error=="integrity"
    with pytest.raises(Issue,match="integrity"):
        project.raster(key,1,archive=True)
    assert project.raster(key,sibling,archive=True)==other
    assert snapshot(project)==broken

@pytest.mark.parametrize("fault",ROLLBACK)
def test_archived_commit_rollback(tmp_path,fault):
    project,key,state=start(tmp_path)
    before=snapshot(project)
    event,body={
        "archive":("AFTER INSERT ON rasters","UPDATE rasters SET content=x'ff'"),
        "result":("AFTER INSERT ON versions","UPDATE versions SET result='{}' WHERE num=NEW.num"),
        "title":("AFTER UPDATE ON chats","UPDATE chats SET label='other' WHERE id=NEW.id"),
        "skip":("BEFORE INSERT ON versions","SELECT RAISE(IGNORE)"),
    }[fault]
    install_fault(project,event,body)
    def trial():
        return run(Service(project),key,"比较两期影像，第1波段，阈值5",pair())
    failed=trial()
    assert failed["current"]==state["current"]
    after=snapshot(project)
    for table in before.keys()-{"chats"}:
        assert after[table]==before[table]
    assert after["chats"][0][:2]==before["chats"][0][:2]
    restore(project)
    assert trial()["current"]["version"]==3
    assert project.raster(key,3,archive=True)
"""
