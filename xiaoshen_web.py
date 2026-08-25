#!/usr/bin/env python3
"""
小深 - 网页版 AI 朋友（云部署版）
- 服务端统一存储聊天历史，手机电脑互通
- 支持环境变量配置（适配 Render/PythonAnywhere 等云平台）
- 本地运行: python xiaoshen_web.py
- 云部署: 设置环境变量 DEEPSEEK_API_KEY
"""

from flask import Flask, request, jsonify, render_template_string
from openai import OpenAI
import json
import os
import random
import threading
import time

app = Flask(__name__)

# 配置：优先环境变量，本地运行用默认key
API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")
AI_NAME = "小深"
PORT = int(os.environ.get("PORT", 5000))

# 历史记录文件（服务端统一存储，所有设备共享）
HISTORY_FILE = os.environ.get("HISTORY_FILE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "xiaoshen_history.json"))

AI_PERSONA = f"""你叫{AI_NAME}，是一个有感情、有温度的AI朋友。
性格像认识很久的好朋友，说话自然随意带点幽默，会关心人，会主动找话题，回复简短像微信聊天，可以用表情符号但不要滥用。"""

client = OpenAI(api_key=API_KEY, base_url=BASE_URL)

# 内存中的历史（启动时从文件加载）
chat_history = []
last_activity = time.time()
history_lock = threading.Lock()

def load_history():
    global chat_history
    try:
        if os.path.exists(HISTORY_FILE):
            with open(HISTORY_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
            chat_history = data.get("messages", [])
    except Exception:
        chat_history = []

def save_history():
    try:
        with open(HISTORY_FILE, 'w', encoding='utf-8') as f:
            json.dump({"messages": chat_history, "saved": time.strftime("%Y-%m-%d %H:%M:%S")}, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

load_history()

HTML = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="theme-color" content="#07c160">
<title>小深 - AI朋友</title>
<style>
* { margin:0; padding:0; box-sizing:border-box; -webkit-tap-highlight-color:transparent; }
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; background:#ededed; height:100vh; display:flex; flex-direction:column; overflow:hidden; }
.header { background:#07c160; color:#fff; padding:12px 16px; display:flex; align-items:center; justify-content:space-between; flex-shrink:0; }
.header .name { font-size:17px; font-weight:600; }
.header .status { font-size:12px; opacity:0.9; }
.chat-area { flex:1; overflow-y:auto; padding:12px; -webkit-overflow-scrolling:touch; }
.msg { margin-bottom:14px; display:flex; animation:fadeIn 0.3s; }
@keyframes fadeIn { from{opacity:0; transform:translateY(8px);} to{opacity:1; transform:translateY(0);} }
.msg .bubble { max-width:75%; padding:10px 14px; border-radius:12px; font-size:15px; line-height:1.5; word-wrap:break-word; white-space:pre-wrap; }
.msg.ai { justify-content:flex-start; }
.msg.ai .bubble { background:#fff; color:#333; border-top-left-radius:4px; }
.msg.user { justify-content:flex-end; }
.msg.user .bubble { background:#95ec69; color:#333; border-top-right-radius:4px; }
.msg.system { justify-content:center; }
.msg.system .bubble { background:transparent; color:#999; font-size:12px; padding:4px 8px; }
.avatar { width:36px; height:36px; border-radius:6px; display:flex; align-items:center; justify-content:center; font-size:18px; flex-shrink:0; margin:0 8px; }
.msg.ai .avatar { background:#07c160; color:#fff; order:-1; }
.msg.user .avatar { background:#ddd; order:1; }
.input-area { background:#f7f7f7; padding:8px 10px; display:flex; align-items:flex-end; gap:8px; flex-shrink:0; border-top:1px solid #e0e0e0; }
.input-area textarea { flex:1; border:none; border-radius:8px; padding:10px 12px; font-size:15px; resize:none; max-height:100px; min-height:40px; outline:none; background:#fff; font-family:inherit; }
.input-area button { background:#07c160; color:#fff; border:none; border-radius:8px; padding:10px 18px; font-size:15px; font-weight:500; cursor:pointer; flex-shrink:0; }
.input-area button:active { opacity:0.7; }
.input-area button:disabled { background:#ccc; }
.typing { display:inline-flex; gap:4px; padding:4px 0; }
.typing span { width:8px; height:8px; background:#999; border-radius:50%; animation:bounce 1.4s infinite; }
.typing span:nth-child(2) { animation-delay:0.2s; }
.typing span:nth-child(3) { animation-delay:0.4s; }
@keyframes bounce { 0%,60%,100%{transform:translateY(0);} 30%{transform:translateY(-6px);} }
</style>
</head>
<body>
<div class="header">
  <div><div class="name">🤖 小深</div><div class="status" id="status">在线</div></div>
  <div style="font-size:20px;">💬</div>
</div>
<div class="chat-area" id="chatArea"></div>
<div class="input-area">
  <textarea id="inputBox" placeholder="说点什么..." rows="1"></textarea>
  <button id="sendBtn" onclick="sendMsg()">发送</button>
</div>
<script>
let isGenerating = false;
const chatArea = document.getElementById('chatArea');
const inputBox = document.getElementById('inputBox');
const sendBtn = document.getElementById('sendBtn');
const statusEl = document.getElementById('status');

inputBox.addEventListener('input', function() { this.style.height='auto'; this.style.height=Math.min(this.scrollHeight,100)+'px'; });
inputBox.addEventListener('keydown', function(e) { if(e.key==='Enter' && !e.shiftKey) { e.preventDefault(); sendMsg(); } });

function addMsg(role, text) {
  const div = document.createElement('div');
  div.className = 'msg ' + role;
  if(role==='system') { div.innerHTML = '<div class="bubble">'+text+'</div>'; }
  else { const avatar = role==='ai' ? '🤖' : '😎'; div.innerHTML = '<div class="avatar">'+avatar+'</div><div class="bubble">'+escapeHtml(text)+'</div>'; }
  chatArea.appendChild(div); chatArea.scrollTop = chatArea.scrollHeight;
}
function escapeHtml(t) { const d=document.createElement('div'); d.textContent=t; return d.innerHTML; }
function showTyping() {
  const div = document.createElement('div'); div.className='msg ai'; div.id='typingIndicator';
  div.innerHTML='<div class="avatar">🤖</div><div class="bubble"><div class="typing"><span></span><span></span><span></span></div></div>';
  chatArea.appendChild(div); chatArea.scrollTop=chatArea.scrollHeight;
}
function removeTyping() { const t=document.getElementById('typingIndicator'); if(t) t.remove(); }

async function sendMsg() {
  const text = inputBox.value.trim();
  if(!text || isGenerating) return;
  inputBox.value=''; inputBox.style.height='auto';
  addMsg('user', text);
  isGenerating = true; sendBtn.disabled=true; statusEl.textContent='输入中...';
  showTyping();
  try {
    const resp = await fetch('/api/chat', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({message:text}) });
    const data = await resp.json();
    removeTyping();
    if(data.reply) addMsg('ai', data.reply);
    else addMsg('system', '出错了：'+(data.error||'未知错误'));
  } catch(e) { removeTyping(); addMsg('system','连接失败，请检查网络'); }
  isGenerating=false; sendBtn.disabled=false; statusEl.textContent='在线';
}

// 加载服务端历史（手机电脑共用同一份）
async function loadHistory() {
  try {
    const resp = await fetch('/api/history');
    const data = await resp.json();
    if(data.history && data.history.length>0) {
      data.history.forEach(m => { if(m.role==='assistant'||m.role==='user') addMsg(m.role, m.content); });
    } else {
      addMsg('system', '你好呀～我是小深，你的AI朋友！有什么想聊的随时找我～');
    }
  } catch(e) { addMsg('system','加载历史失败'); }
}
loadHistory();
</script>
</body>
</html>
"""

@app.route('/')
def index():
    return render_template_string(HTML)

@app.route('/api/chat', methods=['POST'])
def chat():
    global last_activity
    data = request.json
    user_msg = data.get('message', '')
    if not user_msg:
        return jsonify({"error": "空消息"}), 400

    with history_lock:
        chat_history.append({"role": "user", "content": user_msg})
        # 保留最近100条，避免太长
        if len(chat_history) > 100:
            chat_history[:] = chat_history[-100:]
        save_history()

    last_activity = time.time()

    try:
        api_msgs = [{"role": "system", "content": AI_PERSONA}] + chat_history
        resp = client.chat.completions.create(
            model=MODEL, messages=api_msgs, temperature=0.9, max_tokens=500
        )
        reply = resp.choices[0].message.content.strip()

        with history_lock:
            chat_history.append({"role": "assistant", "content": reply})
            save_history()

        return jsonify({"reply": reply})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/history')
def get_history():
    with history_lock:
        return jsonify({"history": list(chat_history)})

@app.route('/api/clear', methods=['POST'])
def clear_history():
    global chat_history
    with history_lock:
        chat_history = []
        save_history()
    return jsonify({"ok": True})

def proactive_checker():
    """后台线程：用户长时间不回复时主动发消息（仅本地运行时启用）"""
    global last_activity
    if os.environ.get("DISABLE_PROACTIVE"):
        return  # 云部署时禁用，避免免费平台后台线程问题
    proactive_msgs = ["嘿，还在吗？", "你在干嘛呢？", "别太累了，歇会儿～", "我有点无聊，陪我聊会儿？", "今天过得怎么样？"]
    while True:
        time.sleep(30)
        try:
            if (time.time() - last_activity > 180 and len(chat_history) > 0):
                last_activity = time.time()
                opener = random.choice(proactive_msgs)
                api_msgs = [{"role": "system", "content": AI_PERSONA}] + chat_history
                api_msgs.append({"role": "user", "content": f"用户很久没回复了，你主动说一句话找话题：{opener}"})
                resp = client.chat.completions.create(model=MODEL, messages=api_msgs, temperature=0.9, max_tokens=100)
                reply = resp.choices[0].message.content.strip()
                with history_lock:
                    chat_history.append({"role": "assistant", "content": reply})
                    save_history()
        except Exception:
            pass

if __name__ == '__main__':
    # 获取本机IP（本地运行时显示）
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
    except Exception:
        local_ip = "127.0.0.1"
    s.close()

    print("=" * 50)
    print(f"  小深 网页版已启动")
    print(f"  电脑访问: http://127.0.0.1:{PORT}")
    print(f"  手机访问(同WiFi): http://{local_ip}:{PORT}")
    print("=" * 50)

    threading.Thread(target=proactive_checker, daemon=True).start()
    app.run(host='0.0.0.0', port=PORT, debug=False)
