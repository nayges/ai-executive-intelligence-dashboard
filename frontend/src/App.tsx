import { Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { EmptyState } from './components/ui'
import Alerts from './pages/Alerts'
import Data from './pages/Data'
import Definitions from './pages/Definitions'
import Drilldown from './pages/Drilldown'
import Explorer from './pages/Explorer'
import Overview from './pages/Overview'
import ReportDetail from './pages/ReportDetail'
import Reports from './pages/Reports'

export default function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Overview />} />
        <Route path="/sales" element={<Explorer source="sales" />} />
        <Route path="/operations" element={<Explorer source="operations" />} />
        <Route path="/alerts" element={<Alerts />} />
        <Route path="/reports" element={<Reports />} />
        <Route path="/reports/:id" element={<ReportDetail />} />
        <Route path="/data" element={<Data />} />
        <Route path="/data/:id" element={<Data />} />
        <Route path="/definitions" element={<Definitions />} />
        <Route path="/drilldown" element={<Drilldown />} />
        <Route path="*" element={<EmptyState title="Page not found" />} />
      </Routes>
    </Layout>
  )
}
