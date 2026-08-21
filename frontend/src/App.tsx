import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/AppShell'
import { AboutPage } from './pages/AboutPage'
import { AnalyzePage } from './pages/AnalyzePage'
import { EvaluationPage } from './pages/EvaluationPage'
import { HistoryPage } from './pages/HistoryPage'
export default function App(){return <BrowserRouter><Routes><Route element={<AppShell/>}><Route path="/" element={<AnalyzePage/>}/><Route path="/history" element={<HistoryPage/>}/><Route path="/about" element={<AboutPage/>}/><Route path="/evaluation" element={<EvaluationPage/>}/></Route></Routes></BrowserRouter>}