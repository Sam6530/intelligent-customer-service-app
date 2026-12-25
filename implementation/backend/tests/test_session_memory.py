import json
from types import SimpleNamespace
import pytest
from app.ai import memory
from app.core.database import short_transaction
from app.models.identity import User
from app.models.qa import Conversation, QuestionMessage, Answer


def test_followup_and_change_of_topic():
    history = [{"role":"user","content":"我想申请休学，需要什么材料？"}]
    assert "休学" in memory.query_for_search("那我应该去哪里提交？", history)
    assert memory.query_for_search("如何申请奖学金？",history)=="如何申请奖学金？"
    assert memory.query_for_search("怎么办",[])=="怎么办"


def test_email_followup_and_consecutive_followups():
    history = [
        {"role": "user", "content": "宁波大学学生电子邮箱开通申请一般需要几个工作日？"},
        {"role": "assistant", "content": "一般2个工作日。"},
    ]
    assert memory.query_for_search("如何通过手机申请？", history) == "学生电子邮箱 如何通过手机申请"
    history += [
        {"role": "user", "content": "如何通过手机申请？"},
        {"role": "assistant", "content": "登录移动端提交申请。"},
    ]
    assert memory.query_for_search("那需要多久？", history) == "学生电子邮箱 那需要多久"


def test_new_topic_is_not_rewritten_with_old_context():
    history = [
        {"role": "user", "content": "宁波大学学生电子邮箱开通申请一般需要几个工作日？"},
        {"role": "assistant", "content": "一般2个工作日。"},
    ]
    assert memory.query_for_search("如何申请奖学金？", history) == "如何申请奖学金？"
    assert memory.query_for_search("图书馆开放时间是什么？", history) == "图书馆开放时间是什么？"
    assert memory.query_for_search("如何通过手机申请校园网？", history) == "如何通过手机申请校园网？"
    assert memory.query_for_search("如何办理护照？", history) == "如何办理护照？"
    assert memory.query_for_search("如何申请公众号？", history) == "如何申请公众号？"
    assert memory.query_for_search("可以通过微信提交吗？", history) == "学生电子邮箱 可以通过微信提交吗"


def test_followup_uses_summary_topic():
    summary = json.dumps({
        "身份自述": [],
        "已问事项": [[1, "我想申请休学，需要什么材料？"]],
        "待澄清": [],
    }, ensure_ascii=False)
    assert memory.query_for_search("那我应该去哪里提交？", [], summary) == "休学 那我应该去哪里提交"


def test_budget():
    data = [(n,"我是本科生，咨询休学"+"问题"*100,"旧规定"*300,"ANSWERED",[]) for n in range(40)]
    cut = memory.split_window(data)
    assert 0 < cut <= 38
    summary = memory.summarize(None,data[:cut])
    assert memory.size(summary)<=800 and "旧规定" not in summary
    assert "本科生" in summary
    assert memory.split_window([(n,"短问题","短答","ANSWERED",[]) for n in range(15)])==0


def test_real_summary_and_cache_fallback(clean_env_and_db,monkeypatch):
    with short_transaction() as db:
        u=User(username="mem_student",display_name="测试",password_hash="synthetic")
        db.add(u)
        db.flush()
        c=Conversation(user_id=u.id,title="休学")
        db.add(c)
        db.flush()
        auth=SimpleNamespace(user_id=u.id)
        cid=c.id
        for n in range(1,16):
            q=QuestionMessage(conversation_id=cid,user_id=u.id,sequence_no=n,
                              content="我是本科生，咨询休学" if n==1 else f"问题{n}",request_id=str(n))
            db.add(q)
            db.flush()
            db.add(Answer(user_id=u.id,conversation_id=cid,question_message_id=q.id,
                          request_id=str(n),content="请补充"*220,status="NEED_CLARIFICATION"))
    assert memory.compress_once()
    with short_transaction() as db:
        c=db.get(Conversation,cid)
        assert 0<c.memory_until<=13
        turns,summary=memory.load_history(db,c,auth)
        assert "本科生" in summary and turns[-1].question=="问题15"
        assert len(c.questions)==15
        with pytest.raises(PermissionError):
            memory.load_history(db,c,SimpleNamespace(user_id="other"))
        assert memory.load_history(db,c,auth)==(turns,summary)
        monkeypatch.setattr(memory,"cache",lambda:None)
        assert memory.load_history(db,c,auth)==(turns,summary)

