import { useState, useMemo } from 'react'
import './App.css'

const initialConversations = [
  { id: 'c1', title: '销售报表查询', messages: [{ role: 'user', content: '近三个月销售额趋势' }] },
  { id: 'c2', title: '用户增长分析', messages: [{ role: 'user', content: '本周新增用户及留存' }] },
]

function Sidebar({ items, selectedId, onSelect }) {
  return (
    <div className="sidebar">
      <div className="sidebar-header">会话列表</div>
      <ul className="conversation-list">
        {items.map((c) => (
          <li
            key={c.id}
            className={c.id === selectedId ? 'conversation-item active' : 'conversation-item'}
            onClick={() => onSelect(c.id)}
          >
            {c.title}
          </li>
        ))}
      </ul>
    </div>
  )
}

function ChatArea({ messages, onSend }) {
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const handleSend = async () => {
    const text = input.trim()
    if (!text) return
    setInput('')
    setError(null)
    onSend({ role: 'user', content: text })
    setLoading(true)
    let acc = ''
    const chunks = ['已', '接', '收', '请', '求', '，', '模', '拟', '分', '段', '回', '复', '。']
    let i = 0
    const timer = setInterval(() => {
      acc += chunks[i]
      i += 1
      if (i >= chunks.length) {
        clearInterval(timer)
        onSend({ role: 'assistant', content: acc })
        setLoading(false)
      }
    }, 120)
  }

  return (
    <div className="chat-area">
      <div className="chat-header">问答</div>
      <div className="messages">
        {messages.map((m, idx) => (
          <div key={idx} className={m.role === 'user' ? 'message user' : 'message assistant'}>
            {m.content}
          </div>
        ))}
        {loading && <div className="message assistant loading">生成中...</div>}
        {error && <div className="message error">{String(error)}</div>}
      </div>
      <div className="input-row">
        <input
          aria-label="chat-input"
          className="chat-input"
          placeholder="请输入问题..."
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') handleSend()
          }}
        />
        <button className="send-btn" onClick={handleSend}>发送</button>
      </div>
    </div>
  )
}

function ChartPanel({ spec }) {
  const maxValue = Math.max(...spec.data.map((item) => item.value), 1)
  return (
    <div className="chart-panel">
      <div className="chart-header">图表</div>
      <div className="chart-title">{spec.title}</div>
      <div className="chart-bars">
        {spec.data.map((item) => (
          <div key={item.label} className="chart-bar">
            <div className="chart-bar-label">{item.label}</div>
            <div className="chart-bar-track">
              <div
                className="chart-bar-fill"
                style={{ width: `${Math.round((item.value / maxValue) * 100)}%` }}
              />
            </div>
            <div className="chart-bar-value">{item.value}</div>
          </div>
        ))}
      </div>
      <pre className="chart-spec">{JSON.stringify(spec, null, 2)}</pre>
    </div>
  )
}

function App() {
  const [conversations, setConversations] = useState(initialConversations)
  const [selectedId, setSelectedId] = useState(initialConversations[0].id)

  const selectedConv = useMemo(
    () => conversations.find((c) => c.id === selectedId) || conversations[0],
    [conversations, selectedId],
  )

  const handleSelect = (id) => setSelectedId(id)

  const handleSend = (msg) => {
    setConversations((prev) =>
      prev.map((c) =>
        c.id === selectedId ? { ...c, messages: [...c.messages, msg] } : c,
      ),
    )
  }

  const mockSpec = {
    type: 'bar',
    title: '近6个月销售额（万）',
    x: '月份',
    y: '销售额',
    data: [
      { label: '10月', value: 120 },
      { label: '11月', value: 86 },
      { label: '12月', value: 150 },
      { label: '1月', value: 132 },
      { label: '2月', value: 98 },
      { label: '3月', value: 168 },
    ],
  }

  return (
    <div className="layout">
      <Sidebar items={conversations} selectedId={selectedId} onSelect={handleSelect} />
      <ChatArea messages={selectedConv.messages} onSend={handleSend} />
      <ChartPanel spec={mockSpec} />
    </div>
  )
}

export default App
