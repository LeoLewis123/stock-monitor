import pandas as pd
import requests
import os
import re

DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY")
FEISHU_WEBHOOK = os.environ.get("FEISHU_WEBHOOK")

def send_feishu(title, text):
    if not FEISHU_WEBHOOK: return
    payload = {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {"title": {"content": title, "tag": "plain_text"}, "template": "purple"},
            "elements": [{"tag": "markdown", "content": text}]
        }
    }
    requests.post(FEISHU_WEBHOOK, json=payload)

def clean_markdown(text):
    """清洗大模型返回的文本，统一飞书卡片的排版"""
    # 1. 把所有的 ## 或 ### 标题，替换成加粗语法
    # 例如："## 一、市场情绪" -> "**一、市场情绪**"
    text = re.sub(r'#+\s*(.*)', r'**\1**', text)
    
    # 2. 统一处理空行
    # 先把连续超过 2 个换行以上的，压缩成 2 个换行（保证段落之间最多只有一个空行）
    text = re.sub(r'\n{3,}', '\n\n', text)
    
    # 3. 确保所有加粗的标题（以 ** 开头和结尾的行）前后各有一个空行
    lines = text.split('\n')
    new_lines = []
    for i, line in enumerate(lines):
        # 如果这行是加粗标题
        if line.strip().startswith('**') and line.strip().endswith('**'):
            # 如果前面不是空行，加一个空行
            if new_lines and new_lines[-1].strip() != '':
                new_lines.append('')
            new_lines.append(line.strip())
            # 后面强制加一个空行（除非是最后一行）
            if i < len(lines) - 1 and lines[i+1].strip() != '':
                new_lines.append('')
        else:
            new_lines.append(line)
            
    # 把可能产生的多余空行再清理一遍
    text = '\n'.join(new_lines)
    text = re.sub(r'\n{3,}', '\n\n', text)
    
    return text.strip()

def analyze():
    try:
        df = pd.read_csv('交易日志.csv', encoding='utf-8-sig')
        df = df.drop_duplicates(subset=['日期', '时间'], keep='last').tail(30)
        recent_data = df.to_csv(index=False) 
    except Exception as e:
        print(f"读取CSV失败: {e}")
        return

    prompt = f"""
    你是一个专业的量化策略分析师。这是用户最近两周的 A 股五步盯盘日志：
    {recent_data}
    
    请结合数据帮我分析：
    1. 最近的市场情绪偏向什么风格？（看竞价和龙头情绪）
    2. 我的盘中判定（如诱多嫌疑、防守）是否有明显的滞后或误判？
    3. 结合大盘量能，给我下周的仓位建议。
    
    【排版要求】
    - 必须使用 Markdown 格式。
    - 段落标题必须使用加粗语法（比如 **一、市场情绪**），不要使用 # 号。
    - 每个段落标题和正文之间，必须空一行。
    - 字数控制在500字以内，直接给出核心结论。
    """

    headers = {"Authorization": f"Bearer {DEEPSEEK_API_KEY}", "Content-Type": "application/json"}
    data = {
        "model": "deepseek-chat",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3
    }
    
    try:
        res = requests.post("https://api.deepseek.com/v1/chat/completions", headers=headers, json=data)
        report = res.json()['choices'][0]['message']['content']
        
        # 重点：发送前，强行清洗一遍文本排版
        clean_report = clean_markdown(report)
        
        send_feishu("【🤖 周末 AI 策略复盘】", clean_report)
        print("AI 分析推送成功！")
    except Exception as e:
        print(f"AI 分析失败: {e}")

if __name__ == "__main__":
    analyze()
