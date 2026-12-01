import { Routes, Route } from 'react-router-dom';
import Layout from './components/Layout';
import CheckPage from './pages/CheckPage';
import './App.css';

// The citation check is the whole app now. The old pages (ResearchPage,
// HistoryPage, EvaluationPage) are kept as files but are no longer linked.
function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<CheckPage />} />
        <Route path="/check" element={<CheckPage />} />
      </Routes>
    </Layout>
  );
}

export default App;
