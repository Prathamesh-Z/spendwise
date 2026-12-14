import { useEffect, useState } from 'react'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const CATEGORIES = ['Food', 'Travel', 'Shopping', 'Bills', 'Education', 'Entertainment', 'Health', 'Other']

export default function App() {
  const [token, setToken] = useState(localStorage.getItem('spendwise_token') || '')
  const [user, setUser] = useState(JSON.parse(localStorage.getItem('spendwise_user') || 'null'))
  const [mode, setMode] = useState('login')
  const [auth, setAuth] = useState({ name: '', email: '', password: '' })
  const [expenses, setExpenses] = useState([])
  const [summary, setSummary] = useState(null)
  const [form, setForm] = useState({ title: '', amount: '', category: 'Food', spent_on: '', note: '' })
  const [filter, setFilter] = useState('All')
  const [error, setError] = useState('')

  const headers = { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` }

  async function load() {
    if (!token) return
    const [e, s] = await Promise.all([
      fetch(`${API}/expenses`, { headers }).then(r => r.json()),
      fetch(`${API}/analytics/summary`, { headers }).then(r => r.json()),
    ])
    if (Array.isArray(e)) setExpenses(e)
    setSummary(s)
  }
  useEffect(() => { load() }, [token])

  async function submitAuth(ev) {
    ev.preventDefault(); setError('')
    const path = mode === 'login' ? '/auth/login' : '/auth/register'
    const res = await fetch(API + path, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(auth),
    })
    const data = await res.json()
    if (!res.ok) return setError(data.detail || 'Something went wrong')
    localStorage.setItem('spendwise_token', data.token)
    localStorage.setItem('spendwise_user', JSON.stringify(data.user))
    setToken(data.token); setUser(data.user)
  }

  async function addExpense(ev) {
    ev.preventDefault(); setError('')
    const body = { ...form, amount: Number(form.amount), spent_on: form.spent_on || null }
    const res = await fetch(`${API}/expenses`, { method: 'POST', headers, body: JSON.stringify(body) })
    if (!res.ok) return setError('Could not add expense')
    setForm({ title: '', amount: '', category: 'Food', spent_on: '', note: '' })
    load()
  }

  async function remove(id) {
    await fetch(`${API}/expenses/${id}`, { method: 'DELETE', headers })
    load()
  }

  function logout() {
    localStorage.removeItem('spendwise_token'); localStorage.removeItem('spendwise_user')
    setToken(''); setUser(null); setExpenses([]); setSummary(null)
  }

  if (!token) return (
    <main className="auth">
      <h1>SpendWise</h1>
      <p className="sub">Track expenses. See where your money actually goes.</p>
      <form onSubmit={submitAuth} className="card">
        {mode === 'register' && <input placeholder="Name" value={auth.name}
          onChange={e => setAuth({ ...auth, name: e.target.value })} required />}
        <input placeholder="Email" type="email" value={auth.email}
          onChange={e => setAuth({ ...auth, email: e.target.value })} required />
        <input placeholder="Password" type="password" value={auth.password}
          onChange={e => setAuth({ ...auth, password: e.target.value })} required />
        {error && <p className="error">{error}</p>}
        <button>{mode === 'login' ? 'Log in' : 'Create account'}</button>
      </form>
      <button className="link" onClick={() => setMode(mode === 'login' ? 'register' : 'login')}>
        {mode === 'login' ? 'New here? Create an account' : 'Already have an account? Log in'}
      </button>
    </main>
  )

  const shown = filter === 'All' ? expenses : expenses.filter(e => e.category === filter)
  const maxCat = Math.max(1, ...(summary?.by_category.map(c => c.total) || [1]))

  return (
    <main className="wrap">
      <header>
        <div><h1>SpendWise</h1><p className="sub">Hi {user?.name} - your spending at a glance</p></div>
        <button className="ghost" onClick={logout}>Log out</button>
      </header>

      <section className="stats">
        <div className="card"><span>Total spent</span><strong>Rs. {summary?.total_spent?.toLocaleString('en-IN') ?? 0}</strong></div>
        <div className="card"><span>Expenses logged</span><strong>{summary?.expense_count ?? 0}</strong></div>
        <div className="card"><span>Top category</span><strong>{summary?.by_category[0]?.category || '-'}</strong></div>
      </section>

      <section className="grid">
        <form onSubmit={addExpense} className="card">
          <h2>Add expense</h2>
          <input placeholder="Title (e.g. Groceries)" value={form.title}
            onChange={e => setForm({ ...form, title: e.target.value })} required />
          <input placeholder="Amount (Rs.)" type="number" min="1" step="0.01" value={form.amount}
            onChange={e => setForm({ ...form, amount: e.target.value })} required />
          <select value={form.category} onChange={e => setForm({ ...form, category: e.target.value })}>
            {CATEGORIES.map(c => <option key={c}>{c}</option>)}
          </select>
          <input type="date" value={form.spent_on}
            onChange={e => setForm({ ...form, spent_on: e.target.value })} />
          <input placeholder="Note (optional)" value={form.note}
            onChange={e => setForm({ ...form, note: e.target.value })} />
          {error && <p className="error">{error}</p>}
          <button>Add expense</button>
        </form>

        <div className="card">
          <h2>Spending by category</h2>
          {summary?.by_category.length ? summary.by_category.map(c => (
            <div key={c.category} className="bar-row">
              <span>{c.category}</span>
              <div className="bar"><i style={{ width: `${(c.total / maxCat) * 100}%` }} /></div>
              <b>Rs. {c.total.toLocaleString('en-IN')}</b>
            </div>
          )) : <p className="sub">No expenses yet. Add your first one.</p>}
        </div>
      </section>

      <section className="card">
        <div className="row">
          <h2>Recent expenses</h2>
          <select value={filter} onChange={e => setFilter(e.target.value)}>
            <option>All</option>{CATEGORIES.map(c => <option key={c}>{c}</option>)}
          </select>
        </div>
        {shown.length ? shown.map(e => (
          <div key={e.id} className="expense">
            <div><b>{e.title}</b><small>{e.category} - {e.spent_on}{e.note ? ` - ${e.note}` : ''}</small></div>
            <div className="row"><b>Rs. {e.amount.toLocaleString('en-IN')}</b>
              <button className="ghost danger" onClick={() => remove(e.id)}>Delete</button></div>
          </div>
        )) : <p className="sub">Nothing here yet.</p>}
      </section>
    </main>
  )
}
