/**
 * Claude AI Chat Demo
 * WebSocket 实时聊天应用
 */

class ChatApp {
    constructor() {
        this.ws = null;
        this.messagesContainer = document.getElementById('messages');
        this.input = document.getElementById('message-input');
        this.sendBtn = document.getElementById('send-btn');
        this.statusEl = document.getElementById('status');
        this.quickActions = document.getElementById('quick-actions');
        this.currentBotMessage = null;
        this.isProcessing = false;

        // 配置 marked
        marked.setOptions({
            breaks: true,
            gfm: true,
            highlight: function(code, lang) {
                if (lang && hljs.getLanguage(lang)) {
                    return hljs.highlight(code, { language: lang }).value;
                }
                return hljs.highlightAuto(code).value;
            }
        });

        this.init();
    }

    init() {
        this.connectWebSocket();
        this.bindEvents();
    }

    connectWebSocket() {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        this.ws = new WebSocket(`${protocol}//${window.location.host}/ws`);

        this.ws.onopen = () => {
            console.log('WebSocket 连接成功');
            this.statusEl.textContent = '● 在线';
            this.statusEl.classList.add('online');
        };

        this.ws.onclose = () => {
            console.log('WebSocket 断开');
            this.statusEl.textContent = '● 离线';
            this.statusEl.classList.remove('online');
            // 3秒后重连
            setTimeout(() => this.connectWebSocket(), 3000);
        };

        this.ws.onerror = (error) => {
            console.error('WebSocket 错误:', error);
        };

        this.ws.onmessage = (event) => {
            const data = JSON.parse(event.data);
            this.handleMessage(data);
        };
    }

    bindEvents() {
        // 发送按钮
        this.sendBtn.addEventListener('click', () => this.sendMessage());

        // 回车发送
        this.input.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                this.sendMessage();
            }
        });

        // 自动调整输入框高度
        this.input.addEventListener('input', () => {
            this.input.style.height = 'auto';
            this.input.style.height = Math.min(this.input.scrollHeight, 120) + 'px';
        });

        // 快捷问题按钮
        document.querySelectorAll('.quick-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const question = btn.dataset.question;
                this.input.value = question;
                this.sendMessage();
            });
        });
    }

    sendMessage() {
        const content = this.input.value.trim();
        if (!content || this.isProcessing) return;

        // 添加用户消息
        this.addMessage(content, 'user');
        this.input.value = '';
        this.input.style.height = 'auto';

        // 隐藏快捷按钮
        if (this.quickActions) {
            this.quickActions.style.display = 'none';
        }

        // 发送到服务器
        this.isProcessing = true;
        this.sendBtn.disabled = true;

        this.ws.send(JSON.stringify({
            type: 'chat',
            content: content
        }));
    }

    handleMessage(data) {
        switch (data.type) {
            case 'typing':
                this.showTypingIndicator();
                break;

            case 'text':
                this.appendBotMessage(data.content);
                break;

            case 'tool':
                this.showToolStatus(data.status);
                break;

            case 'image':
                this.addImage(data.content);
                break;

            case 'emoji':
                this.addEmoji(data.content);
                break;

            case 'done':
                this.finalizeBotMessage(data.content);
                break;

            case 'error':
                this.showError(data.content);
                break;
        }
    }

    addMessage(content, type) {
        const messageDiv = document.createElement('div');
        messageDiv.className = `message ${type}-message`;

        const contentDiv = document.createElement('div');
        contentDiv.className = 'message-content';

        if (type === 'bot') {
            contentDiv.innerHTML = marked.parse(content);
            // 高亮代码块
            contentDiv.querySelectorAll('pre code').forEach(block => {
                hljs.highlightElement(block);
            });
        } else {
            contentDiv.textContent = content;
        }

        messageDiv.appendChild(contentDiv);
        this.messagesContainer.appendChild(messageDiv);
        this.scrollToBottom();

        return messageDiv;
    }

    showTypingIndicator() {
        // 移除已有的打字指示器
        this.hideTypingIndicator();

        const messageDiv = document.createElement('div');
        messageDiv.className = 'message bot-message typing-message';
        messageDiv.innerHTML = `
            <div class="message-content typing-indicator">
                <span></span>
                <span></span>
                <span></span>
            </div>
        `;
        this.messagesContainer.appendChild(messageDiv);
        this.scrollToBottom();
    }

    hideTypingIndicator() {
        const typing = document.querySelector('.typing-message');
        if (typing) typing.remove();
    }

    appendBotMessage(content) {
        // 移除打字指示器
        this.hideTypingIndicator();

        // 如果没有当前消息容器，创建一个
        if (!this.currentBotMessage) {
            const messageDiv = document.createElement('div');
            messageDiv.className = 'message bot-message';
            const contentDiv = document.createElement('div');
            contentDiv.className = 'message-content';
            messageDiv.appendChild(contentDiv);
            this.messagesContainer.appendChild(messageDiv);
            this.currentBotMessage = contentDiv;
            this.currentBotMessage._rawText = '';
        }

        // 追加内容
        this.currentBotMessage._rawText += content;

        // 渲染 Markdown
        this.currentBotMessage.innerHTML = marked.parse(this.currentBotMessage._rawText);

        // 高亮代码块
        this.currentBotMessage.querySelectorAll('pre code').forEach(block => {
            hljs.highlightElement(block);
        });

        this.scrollToBottom();
    }

    finalizeBotMessage(content) {
        // 如果有最终内容，使用它
        if (content && this.currentBotMessage) {
            this.currentBotMessage.innerHTML = marked.parse(content);
            this.currentBotMessage.querySelectorAll('pre code').forEach(block => {
                hljs.highlightElement(block);
            });
        }

        this.currentBotMessage = null;
        this.hideTypingIndicator();
        this.isProcessing = false;
        this.sendBtn.disabled = false;
    }

    showToolStatus(status) {
        // 移除打字指示器
        this.hideTypingIndicator();

        // 移除旧的工具状态
        const oldStatus = document.querySelector('.tool-status-message');
        if (oldStatus) oldStatus.remove();

        const statusDiv = document.createElement('div');
        statusDiv.className = 'message bot-message tool-status-message';
        statusDiv.innerHTML = `<div class="message-content tool-status">${status}</div>`;
        this.messagesContainer.appendChild(statusDiv);
        this.scrollToBottom();

        // 3秒后移除
        setTimeout(() => {
            if (statusDiv.parentNode) {
                statusDiv.remove();
            }
        }, 3000);
    }

    addImage(base64Data) {
        // 移除打字指示器
        this.hideTypingIndicator();

        const messageDiv = document.createElement('div');
        messageDiv.className = 'message bot-message';

        const img = document.createElement('img');
        img.src = base64Data;
        img.alt = 'Generated Image';
        img.loading = 'lazy';

        // 点击放大
        img.addEventListener('click', () => {
            window.open(base64Data, '_blank');
        });

        messageDiv.appendChild(img);
        this.messagesContainer.appendChild(messageDiv);
        this.scrollToBottom();
    }

    addEmoji(base64Data) {
        // 表情图片 - 尺寸较小，不单独成消息
        const img = document.createElement('img');
        img.src = base64Data;
        img.alt = 'Emoji';
        img.className = 'emoji-image';
        img.style.cssText = 'width: 80px; height: 80px; border-radius: 12px; margin: 4px;';

        // 如果有当前消息容器，追加到里面
        if (this.currentBotMessage) {
            this.currentBotMessage.appendChild(img);
        } else {
            // 否则创建新消息
            const messageDiv = document.createElement('div');
            messageDiv.className = 'message bot-message';
            const contentDiv = document.createElement('div');
            contentDiv.className = 'message-content';
            contentDiv.appendChild(img);
            messageDiv.appendChild(contentDiv);
            this.messagesContainer.appendChild(messageDiv);
        }
        this.scrollToBottom();
    }

    showError(content) {
        this.hideTypingIndicator();
        this.currentBotMessage = null;
        this.isProcessing = false;
        this.sendBtn.disabled = false;

        const messageDiv = document.createElement('div');
        messageDiv.className = 'message bot-message error-message';
        messageDiv.innerHTML = `<div class="message-content">❌ ${this.escapeHtml(content)}</div>`;
        this.messagesContainer.appendChild(messageDiv);
        this.scrollToBottom();
    }

    escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }

    scrollToBottom() {
        this.messagesContainer.scrollTop = this.messagesContainer.scrollHeight;
    }
}

// 初始化应用
document.addEventListener('DOMContentLoaded', () => {
    window.chatApp = new ChatApp();
});
