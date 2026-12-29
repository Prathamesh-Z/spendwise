import { useEffect, useState } from 'react'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const CATEGORIES = ['Food', 'Travel', 'Shopping', 'Bills', 'Education', 'Entertainment', 'Health', 'Other']

export default function App() {
  const [token, setToken] = useState(localStorage.getItem('spendwise_token') || '')
  const [user, setUser] = useState(() => { try { return JSON.parse(localStorage.getItem('spendwise_user') || 'null') } catch { return null } })
  const [mode, setMode] = useState('login')
  const [auth, setAuth] = useState({ name: '', email: '', password: '' })
  const [expenses, setExpenses] = useState([])
  const [summary, setSummary] = useState(null)
  const [form, setForm] = useState({ title: '', amount: '', category: 'Food', spent_on: '', note: '' })
  const [filter, setFilter] = useState('All')
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [editing, setEditing] = useState(null)
  const [loading, setLoading] = useState(false)
  const [busy, setBusy] = useState(false)
  const [admin, setAdmin] = useState(null)

  const headers = { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` }

  async function load() {
    if (!token) return
    setLoading(true)
    try {
      const [er, sr] = await Promise.all([
        fetch(`${API}/expenses`, { headers }),
        fetch(`${API}/analytics/summary`, { headers }),
      ])
      if (er.status === 401 || sr.status === 401) return logout()
      const [e, s] = await Promise.all([er.json(), sr.json()])
      if (Array.isArray(e)) setExpenses(e)
      if (s && Array.isArray(s.by_category)) setSummary(s)
      if (user?.role === 'admin') {
        const ar = await fetch(`${API}/admin/overview`, { headers })
        if (ar.ok) setAdmin(await ar.json())
      }
    } catch {
      setError('Cannot reach backend. Is uvicorn running on port 8000?')
    } finally { setLoading(false) }
  }
  useEffect(() => { load() }, [token])

  async function submitAuth(ev) {
    ev.preventDefault(); setError('')
    const path = mode === 'login' ? '/auth/login' : '/auth/register'
    let res
    try {
      res = await fetch(API + path, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(auth),
      })
    } catch {
      return setError('Cannot reach backend. Is uvicorn running on port 8000?')
    }
    const data = await res.json().catch(() => ({}))
    if (!res.ok) return setError(typeof data.detail === 'string' ? data.detail : 'Check your details and try again')
    localStorage.setItem('spendwise_token', data.token)
    localStorage.setItem('spendwise_user', JSON.stringify(data.user))
    setToken(data.token); setUser(data.user)
  }

  async function addExpense(ev) {
    ev.preventDefault(); setError('')
    if (!form.title.trim() || !(Number(form.amount) > 0)) return setError('Enter a title and an amount above 0')
    setBusy(true)
    try {
      const body = { ...form, title: form.title.trim(), amount: Number(form.amount), spent_on: form.spent_on || null }
      const res = await fetch(editing ? `${API}/expenses/${editing}` : `${API}/expenses`,
        { method: editing ? 'PUT' : 'POST', headers, body: JSON.stringify(body) })
      const data = await res.json().catch(() => ({}))
      if (res.status === 401) return logout()
      if (!res.ok) return setError(typeof data.detail === 'string' ? data.detail : 'Could not save expense')
      setForm({ title: '', amount: '', category: 'Food', spent_on: '', note: '' }); setEditing(null)
      load()
    } catch { setError('Cannot reach backend. Is uvicorn running on port 8000?') }
    finally { setBusy(false) }
  }

  function startEdit(e) {
    setEditing(e.id)
    setForm({ title: e.title, amount: String(e.amount), category: e.category, spent_on: e.spent_on, note: e.note || '' })
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  async function remove(id) {
    if (!window.confirm('Delete this expense?')) return
    try {
      const res = await fetch(`${API}/expenses/${id}`, { method: 'DELETE', headers })
      if (res.status === 401) return logout()
      if (!res.ok) return setError('Could not delete expense')
      load()
    } catch { setError('Cannot reach backend. Is uvicorn running on port 8000?') }
  }

  function logout() {
    localStorage.removeItem('spendwise_token'); localStorage.removeItem('spendwise_user')
    setToken(''); setUser(null); setExpenses([]); setSummary(null); setAdmin(null)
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

  const shown = expenses.filter(e => (filter === 'All' || e.category === filter) && e.title.toLowerCase().includes(search.trim().toLowerCase()))
  const categories = summary?.by_category || []
  const maxCat = Math.max(1, ...categories.map(c => c.total))

  return (
    <main className="wrap">
      <header>
        <div><h1>SpendWise</h1><p className="sub">Hi {user?.name} - your spending at a glance</p></div>
        <button className="ghost" onClick={logout}>Log out</button>
      </header>

      <section className="stats">
        <div className="card"><span>Total spent</span><strong>Rs. {summary?.total_spent?.toLocaleString('en-IN') ?? 0}</strong></div>
        <div className="card"><span>Expenses logged</span><strong>{summary?.expense_count ?? 0}</strong></div>
        <div className="card"><span>This month</span><strong>Rs. {summary?.monthly_spent?.toLocaleString('en-IN') ?? 0}</strong></div>
        <div className="card"><span>Top category</span><strong>{summary?.top_category || categories[0]?.category || '-'}</strong></div>
      </section>

      {user?.role === 'admin' && admin && (
        <section className="card">
          <h2>Admin overview</h2>
          <p className="sub">Platform totals (admin role only): {admin.total_users} users, {admin.total_expenses} expenses, Rs. {admin.total_amount?.toLocaleString('en-IN')} tracked.</p>
        </section>
      )}

      <section className="grid">
        <form onSubmit={addExpense} className="card">
          <h2>{editing ? 'Edit expense' : 'Add expense'}</h2>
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
          <button disabled={busy}>{busy ? 'Saving...' : editing ? 'Save changes' : 'Add expense'}</button>
          {editing && <button type="button" className="ghost" onClick={() => { setEditing(null); setForm({ title: '', amount: '', category: 'Food', spent_on: '', note: '' }) }}>Cancel edit</button>}
        </form>

        <div className="card">
          <h2>Spending by category</h2>
          {categories.length ? categories.map(c => (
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
          <input placeholder="Search expenses" value={search} onChange={e => setSearch(e.target.value)} />
          <select value={filter} onChange={e => setFilter(e.target.value)}>
            <option>All</option>{CATEGORIES.map(c => <option key={c}>{c}</option>)}
          </select>
        </div>
        {loading ? <p className="sub">Loading...</p> : shown.length ? shown.map(e => (
          <div key={e.id} className="expense">
            <div><b>{e.title}</b><small>{e.category} - {e.spent_on}{e.note ? ` - ${e.note}` : ''}</small></div>
            <div className="row"><b>Rs. {e.amount.toLocaleString('en-IN')}</b>
              <button className="ghost" onClick={() => startEdit(e)}>Edit</button>
              <button className="ghost danger" onClick={() => remove(e.id)}>Delete</button></div>
          </div>
        )) : <p className="sub">{expenses.length ? 'No expenses match your search/filter.' : 'Nothing here yet. Add your first expense above.'}</p>}
      </section>
    </main>
  )
}
