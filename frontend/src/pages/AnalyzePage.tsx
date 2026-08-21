import { ArrowRight, SearchCheck, ShieldCheck, Sparkles } from 'lucide-react'
import { useEffect, useState } from 'react'
import { AnalysisProgress } from '../components/AnalysisProgress'
import { EvidenceRequest } from '../components/EvidenceRequest'
import { Report } from '../components/Report'
import { continueInvestigation, startInvestigation } from '../services/api'
import { addHistory } from '../services/history'
import type { AnalysisResult, InvestigationCase, SuppliedEvidence } from '../types/analysis'

const examples: Record<string,string> = {
  'Equipment check': 'Virtual Assistant needed for growing startup. Flexible hours, $45/hr. Must purchase home office equipment using a company-provided check during week 1. Send resume to hiring.manager.startuptalent@gmail.com.',
  'Registration fee': 'Remote Data Entry — $1,000 per day with no experience required. Pay a $75 registration fee today to unlock your position. Contact us only through Telegram. Respond within 30 minutes to secure your slot.',
  'Missing employer evidence': "We're hiring a software engineer. Apply by emailing johnsmith@gmail.com.",
}

export function AnalyzePage() {
  const [text,setText]=useState('')
  const [caseData,setCaseData]=useState<InvestigationCase|null>(null)
  const [result,setResult]=useState<AnalysisResult|null>(null)
  const [evidence,setEvidence]=useState<SuppliedEvidence>({})
  const [busy,setBusy]=useState(false)
  const [progress,setProgress]=useState(0)
  const [error,setError]=useState('')

  useEffect(()=>{ if(!busy)return; const id=window.setInterval(()=>setProgress(value=>Math.min(5,value+1)),900); return()=>window.clearInterval(id)},[busy])
  const accept=(response:Awaited<ReturnType<typeof startInvestigation>>)=>{setCaseData(response.investigation);if(response.investigation.analysis){const completed={analysis:response.investigation.analysis,evidence_sources:response.evidence_sources};setResult(completed);addHistory(completed)}}
  const run=async(continueAvailable=false)=>{if(text.trim().length<20){setError('Paste at least 20 characters from the job posting.');return}setBusy(true);setProgress(caseData?2:0);setError('');try{accept(caseData?await continueInvestigation(caseData.investigation_id,evidence,continueAvailable):await startInvestigation(text,evidence,continueAvailable))}catch(reason){setError(reason instanceof Error?reason.message:'The investigation could not be completed.')}finally{setBusy(false)}}
  const reset=()=>{setResult(null);setCaseData(null);setEvidence({});setText('');setError('')}
  if(result)return <Report result={result} onReset={reset}/>
  return <div className="mx-auto max-w-5xl px-4 py-12 md:px-8 md:py-20"><header className="mx-auto max-w-3xl text-center"><span className="inline-flex items-center gap-2 rounded-full border border-mint/20 bg-mint/7 px-3 py-1.5 text-[10px] font-bold uppercase tracking-[.16em] text-mint"><ShieldCheck size={14}/>Evidence-first job protection</span><h1 className="mt-6 font-display text-4xl font-extrabold leading-tight md:text-6xl">Investigate before you <span className="text-mint">apply.</span></h1><p className="mx-auto mt-5 max-w-2xl text-sm leading-7 text-slate-400 md:text-base">Understand the risk, identify missing evidence, investigate the employer, and challenge the result before making a decision.</p></header>
    <section className="panel mt-10 p-5 md:p-7"><div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between"><div><p className="eyebrow">New investigation</p><h2 className="mt-1 font-display text-xl font-bold">Analyze a job posting</h2></div><select className="focus-ring rounded-xl border border-line bg-raised px-3 py-2.5 text-xs text-slate-300" defaultValue="" onChange={e=>setText(examples[e.target.value]||text)}><option value="">Load example</option>{Object.keys(examples).map(x=><option key={x}>{x}</option>)}</select></div><textarea className="focus-ring mt-5 min-h-64 w-full resize-y rounded-2xl border border-line bg-canvas p-5 text-sm leading-6 text-white placeholder:text-slate-600" placeholder="Paste the complete job posting here…" value={text} disabled={busy||!!caseData} onChange={e=>setText(e.target.value)}/><div className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between"><span className="text-[11px] text-muted">{text.length.toLocaleString()} characters · Your evidence remains under your control</span>{!caseData&&<button className="button-primary" onClick={()=>run()} disabled={busy}>{busy?'Investigating…':<>Analyze posting <ArrowRight size={16}/></>}</button>}</div>{busy&&<AnalysisProgress active={progress}/>} {error&&<p className="mt-5 rounded-xl border border-danger/25 bg-danger/8 p-4 text-sm text-danger">{error}</p>}</section>
    {caseData&&!caseData.analysis&&<EvidenceRequest report={caseData.completeness} evidence={evidence} setEvidence={setEvidence} onSubmit={()=>run(false)} onContinue={()=>run(true)} busy={busy}/>}<div className="mt-8 flex flex-wrap items-center justify-center gap-4 text-[9px] font-bold tracking-[.15em] text-slate-600"><span className="flex items-center gap-2"><Sparkles size={13}/>CLAIM EXTRACTION</span><span className="flex items-center gap-2"><SearchCheck size={13}/>EXTERNAL EVIDENCE</span><span className="flex items-center gap-2"><ShieldCheck size={13}/>ADVERSARIAL REVIEW</span></div></div>
}