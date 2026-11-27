import { Routes, Route } from 'react-router-dom';
import Layout from './components/Layout';
import ResearchPage from './pages/ResearchPage';
import HistoryPage from './pages/HistoryPage';
import EvaluationPage from './pages/EvaluationPage';
import CheckPage from './pages/CheckPage';
import './App.css';

function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<ResearchPage />} />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/evaluation" element={<EvaluationPage />} />
        <Route path="/check" element={<CheckPage />} />
      </Routes>
    </Layout>
  );
}

export default App;
