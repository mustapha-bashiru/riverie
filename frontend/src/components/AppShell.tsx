import { Activity, FlaskConical, History, Info, Menu, ShieldCheck, X } from 'lucide-react'
import { useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'

const userNavigation = [
  { to: '/', label: 'Analyze', icon: Activity },
  { to: '/history', label: 'History', icon: History },
  { to: '/about', label: 'About', icon: Info },
]

export function AppShell() {
  const [open, setOpen] = useState(false)
  const links = (items: typeof userNavigation) => items.map(({ to, label, icon: Icon }) => (
    <NavLink
      key={to}
      to={to}
      end={to === '/'}
      onClick={() => setOpen(false)}
      className={({ isActive }) => `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-semibold transition ${isActive ? 'bg-mint/10 text-mint' : 'text-slate-400 hover:bg-white/4 hover:text-white'}`}
    >
      <Icon size={18} /> {label}
    </NavLink>
  ))

  return (
    <div className="min-h-screen bg-canvas text-slate-100">
      <div className="pointer-events-none fixed inset-0 bg-[radial-gradient(circle_at_58%_-20%,rgba(42,88,101,.24),transparent_38%)]" />
      <header className="sticky top-0 z-40 flex h-16 items-center border-b border-line bg-canvas/90 px-4 backdrop-blur lg:hidden">
        <NavLink to="/" className="flex items-center gap-3">
          <span className="grid size-9 place-items-center rounded-xl border border-mint/25 bg-mint/10 text-mint"><ShieldCheck size={19} /></span>
          <span className="font-display text-sm font-extrabold tracking-[.12em]">JOBSHIELD AI</span>
        </NavLink>
        <button className="ml-auto rounded-lg p-2 text-slate-400" onClick={() => setOpen(value => !value)} aria-label="Toggle navigation">
          {open ? <X /> : <Menu />}
        </button>
      </header>

      <aside className={`${open ? 'flex' : 'hidden'} fixed inset-x-0 top-16 z-30 h-[calc(100vh-4rem)] flex-col border-r border-line bg-canvas p-5 lg:inset-y-0 lg:left-0 lg:top-0 lg:flex lg:h-screen lg:w-64`}>
        <NavLink to="/" className="hidden items-center gap-3 px-2 pb-8 lg:flex">
          <span className="grid size-10 place-items-center rounded-xl border border-mint/25 bg-mint/10 text-mint"><ShieldCheck size={21} /></span>
          <span><b className="block font-display text-sm font-extrabold tracking-[.12em]">JOBSHIELD AI</b><small className="mt-1 block text-[9px] tracking-[.16em] text-slate-500">RISK INTELLIGENCE</small></span>
        </NavLink>
        <nav className="space-y-1">{links(userNavigation)}</nav>
        <div className="mt-auto border-t border-line pt-5">
          <p className="mb-2 px-3 text-[9px] font-bold tracking-[.16em] text-slate-600">DEVELOPER</p>
          {links([{ to: '/evaluation', label: 'Evaluation', icon: FlaskConical }])}
          <div className="mt-5 flex items-center gap-3 rounded-xl border border-line bg-surface px-3 py-3">
            <span className="size-2 rounded-full bg-mint shadow-[0_0_12px_#65e7c1]" />
            <span><b className="block text-xs">System operational</b><small className="text-[10px] text-slate-500">Evidence services ready</small></span>
          </div>
        </div>
      </aside>
      <main className="relative lg:pl-64"><Outlet /></main>
    </div>
  )
}