import pandas as pd
import requests
import os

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

def analyze():
    try:
        df = pd.read_csv('交易日志.csv', encoding='utf-8-sig')
        # 去重并取最近 30 条，防止历史测试数据干扰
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
    （用中文输出，排版清晰，直接给出核心结论，字数控制在500字以内）。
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
        send_feishu("【🤖 周末 AI 策略复盘】", report)
        print("AI 分析推送成功！")
    except Exception as e:
        print(f"AI 分析失败: {e}")

if __name__ == "__main__":
    analyze()
