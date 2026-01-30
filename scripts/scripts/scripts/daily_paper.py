import os
import requests
import feedparser
import datetime
import pytz

# 配置：抓取 arXiv 计算机科学(CS) -> 人工智能(AI) 领域的最新论文
RSS_URL = "http://export.arxiv.org/rss/cs.AI"
# 微信公众号接口配置（从环境变量获取）
WX_APPID = os.environ.get("WX_APPID")
WX_APPSECRET = os.environ.get("WX_APPSECRET")

def fetch_arxiv_papers():
    """抓取arXiv指定领域的最新论文"""
    print(f"正在抓取: {RSS_URL} ...")
    feed = feedparser.parse(RSS_URL)
    
    # 获取当前 UTC 时间（arXiv时间为UTC）
    utc_now = datetime.datetime.now(datetime.timezone.utc)
    one_day_ago = utc_now - datetime.timedelta(days=1)
    
    papers = []
    for entry in feed.entries:
        # 解析论文发布时间
        published_time = datetime.datetime(*entry.published_parsed[:6], tzinfo=datetime.timezone.utc)
        
        # 筛选过去24小时内的论文
        if published_time > one_day_ago:
            paper_info = {
                "title": entry.title.replace('\n', ' '),
                "link": entry.link,
                "summary": entry.summary.replace('\n', ' ')[:200] + "..." # 截取摘要前200字
            }
            papers.append(paper_info)
            
    # 兜底逻辑：24小时无新论文时取最新3篇
    if not papers:
        print("未发现24小时内的更新，抓取最新3篇作为示例。")
        for entry in feed.entries[:3]:
            papers.append({
                "title": entry.title.replace('\n', ' '),
                "link": entry.link,
                "summary": entry.summary.replace('\n', ' ')[:200] + "..."
            })
    return papers

def get_wechat_access_token():
    """获取微信公众号接口凭证（access_token，有效期2小时）"""
    if not WX_APPID or not WX_APPSECRET:
        print("错误：未配置微信APPID/APPSECRET环境变量")
        return None
    
    url = f"https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid={WX_APPID}&secret={WX_APPSECRET}"
    try:
        response = requests.get(url)
        res_json = response.json()
        if "access_token" in res_json:
            return res_json["access_token"]
        else:
            print(f"获取access_token失败: {res_json}")
            return None
    except Exception as e:
        print(f"获取access_token异常: {e}")
        return None

def create_wechat_news(access_token, papers):
    """创建微信公众号图文素材（发布前需先创建素材）"""
    if not papers:
        print("无论文数据，无需创建图文素材")
        return None
    
    # 组装图文标题和内容
    today = datetime.date.today().strftime("%Y-%m-%d")
    main_title = f"【arXiv每日精选】{today} AI领域最新论文"
    
    # 微信图文素材格式（固定结构）
    articles = [{
        "title": main_title,
        "thumb_media_id": "",  # 可选：封面图片media_id（需提前上传）
        "author": "arXiv每日推送",
        "digest": "每日精选arXiv AI领域最新研究论文，速览前沿动态",
        "show_cover_pic": 0,  # 0=不显示封面，1=显示
        "content": "",  # 正文（HTML格式）
        "content_source_url": "",
        "need_open_comment": 0,
        "only_fans_can_comment": 0
    }]
    
    # 拼接正文（HTML格式适配公众号排版）
    content_html = f"<h2>{main_title}</h2><p>更新时间：{today}</p><hr/>"
    for i, p in enumerate(papers, 1):
        content_html += f"""
        <h3>{i}. {p['title']}</h3>
        <p><strong>原文链接：</strong><a href="{p['link']}">{p['link']}</a></p>
        <p><strong>摘要：</strong>{p['summary']}</p>
        <hr/>
        """
    articles[0]["content"] = content_html
    
    # 调用创建素材接口
    url = f"https://api.weixin.qq.com/cgi-bin/material/add_news?access_token={access_token}"
    try:
        response = requests.post(url, json={"articles": articles})
        res_json = response.json()
        if "media_id" in res_json:
            print(f"创建图文素材成功，media_id: {res_json['media_id']}")
            return res_json["media_id"]
        else:
            print(f"创建图文素材失败: {res_json}")
            return None
    except Exception as e:
        print(f"创建图文素材异常: {e}")
        return None

def publish_wechat_news(access_token, media_id):
    """将图文素材发布到微信公众号（正式公开）"""
    if not media_id:
        print("无media_id，无法发布")
        return False
    
    url = f"https://api.weixin.qq.com/cgi-bin/freepublish/submit?access_token={access_token}"
    data = {
        "media_id": media_id,
        "notice_user_info": 0  # 0=不通知粉丝，1=通知
    }
    try:
        response = requests.post(url, json=data)
        res_json = response.json()
        if res_json.get("errcode") == 0:
            print(f"公众号发布成功！发布ID: {res_json['publish_id']}")
            return True
        else:
            print(f"公众号发布失败: {res_json}")
            return False
    except Exception as e:
        print(f"公众号发布异常: {e}")
        return False

def send_to_wechat(papers):
    """（可选）推送到Server酱（个人微信）"""
    sct_key = os.environ.get("SERVERCHAN_KEY")
    if not sct_key:
        print("提示：未配置SERVERCHAN_KEY，跳过个人微信推送")
        return

    # 组装推送内容
    if not papers:
        title = "今日学术资讯：无新论文更新"
        content = "过去24小时未检测到新论文。"
    else:
        title = f"今日学术资讯：发现 {len(papers)} 篇新论文"
        content = ""
        for i, p in enumerate(papers, 1):
            content += f"### {i}. {p['title']}\n"
            content += f"- **链接**: [点击跳转]({p['link']})\n"
            content += f"- **摘要**: {p['summary']}\n\n"

    # 调用Server酱API推送
    url = f"https://sctapi.ftqq.com/{sct_key}.send"
    data = {"title": title, "desp": content}
    response = requests.post(url, data=data)
    if response.status_code == 200:
        print("Server酱推送成功！")
    else:
        print(f"Server酱推送失败: {response.text}")

if __name__ == "__main__":
    print("任务开始...")
    try:
        # 1. 抓取arXiv论文
        latest_papers = fetch_arxiv_papers()
        
        # 2. 推送到个人微信（可选）
        send_to_wechat(latest_papers)
        
        # 3. 发布到微信公众号（核心功能）
        if latest_papers:
            access_token = get_wechat_access_token()
            if access_token:
                media_id = create_wechat_news(access_token, latest_papers)
                if media_id:
                    publish_wechat_news(access_token, media_id)
        else:
            print("无论文数据，跳过公众号发布")
    except Exception as e:
        print(f"任务执行失败: {e}")
