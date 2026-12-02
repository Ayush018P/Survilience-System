import React, { useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Play } from 'lucide-react';
import toast from 'react-hot-toast';
import apiClient from '../api/client';
import './SocPages.css';

const ModelLabPage = () => {
  const [models, setModels] = useState([]);
  const [benchmark, setBenchmark] = useState(null);
  const [trainStatus, setTrainStatus] = useState({ status: 'idle', details: {} });
  const [trainForm, setTrainForm] = useState({ epochs: 100, batch_size: 32, learning_rate: 0.001, notes: '' });
  const [runningBench, setRunningBench] = useState(false);
  const [includeAblation, setIncludeAblation] = useState(false);
  const [datasetScope, setDatasetScope] = useState('real_only');
  const [fusionStrategy, setFusionStrategy] = useState('uncertainty_aware');
  const [useMultiTemplate, setUseMultiTemplate] = useState(true);

  const loadLab = async () => {
    try {
      const [mRes, bRes, tRes] = await Promise.all([
        apiClient.get('/models'),
        apiClient.get('/models/benchmark/latest'),
        apiClient.get('/train/status'),
      ]);
      setModels(mRes.data?.models || []);
      setBenchmark(bRes.data?.available ? bRes.data.report : null);
      setTrainStatus(tRes.data || { status: 'idle', details: {} });
    } catch {
      toast.error('Failed to load Model Lab data');
    }
  };

  useEffect(() => {
    loadLab();
  }, []);

  const handleRunBenchmark = async () => {
    setRunningBench(true);
    try {
      const qs = new URLSearchParams({
        dataset_scope: datasetScope,
        use_multi_template: String(useMultiTemplate),
        fusion_strategy: fusionStrategy,
        include_snn_ablation: String(includeAblation),
      });
      const res = await apiClient.post(`/models/benchmark?${qs.toString()}`);
      setBenchmark(res.data);
      toast.success('Benchmark completed');
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Benchmark failed');
    } finally {
      setRunningBench(false);
    }
  };

  const handleTrain = async (e) => {
    e.preventDefault();
    try {
      await apiClient.post('/train', trainForm);
      toast.success('SNN training job queued');
      loadLab();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Training failed to start');
    }
  };

  const handleActivate = async (modelId) => {
    try {
      await apiClient.post(`/models/${modelId}/activate`);
      toast.success(`Activated model #${modelId}`);
      loadLab();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Activation failed');
    }
  };

  const activeModel = models.find((m) => m.is_active);
  const modeEntries = benchmark?.modes ? Object.entries(benchmark.modes) : [];
  const chartData = modeEntries.map(([name, m]) => ({
    name,
    accuracyPct: Number((m.accuracy * 100).toFixed(1)),
    latencyMs: m.avg_latency_ms,
  }));

  const hasSufficientEvalData =
    benchmark && (benchmark.methodology?.test_samples_count || 0) >= 10;

  return (
    <div className="soc-page">
      <div className="soc-header">
        <div>
          <h2>Model Lab — Hybrid CNN–SNN Research & Benchmarking</h2>
          <div className="soc-subtitle">
            MTCNN + InceptionResnetV1 (512-d) + Poisson-Encoded LIF SNN · Recognition-head zero-leakage evaluation
          </div>
        </div>
        <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', flexWrap: 'wrap' }}>
          <select className="soc-select" value={datasetScope} onChange={(e) => setDatasetScope(e.target.value)}>
            <option value="mixed_preliminary">Scope: Mixed Preliminary</option>
            <option value="real_only">Scope: Real Enrolled Only</option>
          </select>
          <select className="soc-select" value={fusionStrategy} onChange={(e) => setFusionStrategy(e.target.value)}>
            <option value="uncertainty_aware">Fusion: Uncertainty-Aware</option>
            <option value="agreement_based">Fusion: Agreement-Based</option>
            <option value="weighted_calibrated">Fusion: Weighted Calibrated</option>
            <option value="cnn_priority">Fusion: CNN Priority</option>
          </select>
          <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: 4 }}>
            <input type="checkbox" checked={useMultiTemplate} onChange={(e) => setUseMultiTemplate(e.target.checked)} />
            Multi-Template
          </label>
          <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: 4 }}>
            <input type="checkbox" checked={includeAblation} onChange={(e) => setIncludeAblation(e.target.checked)} />
            SNN Ablation
          </label>
          <button className="soc-btn primary" onClick={handleRunBenchmark} disabled={runningBench}>
            <Play size={14} /> {runningBench ? 'Running Benchmark...' : 'Run 5-Mode Benchmark'}
          </button>
        </div>
      </div>


      <div className="soc-kpi-grid">
        <div className="soc-kpi">
          <div className="soc-kpi-label">Active SNN Checkpoint</div>
          <div className="soc-kpi-value" style={{ fontSize: '1.1rem' }}>{activeModel?.version || 'None'}</div>
          <div className="soc-kpi-meta">{activeModel ? `${activeModel.num_classes} classes · ${activeModel.num_epochs} epochs` : 'No active SNN'}</div>
        </div>
        <div className="soc-kpi">
          <div className="soc-kpi-label">Training Pipeline</div>
          <div className="soc-kpi-value" style={{ fontSize: '1.1rem', textTransform: 'uppercase' }}>{trainStatus.status}</div>
          <div className="soc-kpi-meta">{trainStatus.details?.error || (trainStatus.details?.version ? `Last: ${trainStatus.details.version}` : 'Idle')}</div>
        </div>
        <div className="soc-kpi">
          <div className="soc-kpi-label">Calibration & Sessions</div>
          <div className="soc-kpi-value" style={{ fontSize: '0.95rem' }}>{benchmark?.calibration?.status || 'Not run'}</div>
          <div className="soc-kpi-meta">{benchmark ? `Sessions: ${(benchmark.dataset_composition?.capture_sessions || []).join(', ')}` : 'Run benchmark to fit calibrator'}</div>
        </div>
        <div className="soc-kpi">
          <div className="soc-kpi-label">Eval Scope</div>
          <div className="soc-kpi-value" style={{ fontSize: '1.05rem' }}>Recognition Head</div>
          <div className="soc-kpi-meta">{benchmark ? `${benchmark.methodology.test_samples_count} test / ${benchmark.methodology.unknown_probes_count} unknown (${benchmark.latency_repeats || 1}x repeats)` : 'Run benchmark to measure'}</div>
        </div>
      </div>

      {!benchmark ? (
        <div className="soc-panel">
          <div className="soc-empty">No benchmark results recorded yet. Click <strong>Run 5-Mode Benchmark</strong> to evaluate CNN, SNN, Static Hybrid, Adaptive Hybrid, and Non-Spiking MLP Ablation.</div>
        </div>
      ) : !hasSufficientEvalData ? (
        <div className="soc-panel">
          <div className="soc-empty">
            Insufficient evaluation data ({benchmark.methodology?.known_subjects_count || 0} known subjects, {benchmark.methodology?.test_samples_count || 0} test samples). Enroll at least 15–20 consented subjects across independent capture sessions (plus unknown participants) before reporting benchmark metrics.
          </div>
        </div>
      ) : (
        <>
          <div className="soc-panel">
            <div className="soc-panel-header">
              <h3 className="soc-panel-title">5-Mode Comparative Results (Zero Data Leakage, Split: {benchmark.methodology.split})</h3>
              <span className="soc-subtitle">Env: PyTorch {benchmark.environment.torch} ({benchmark.environment.device})</span>
            </div>
            <div className="soc-table-wrap">
              <table className="soc-table">
                <thead>
                  <tr>
                    <th>Approach</th>
                    <th>Accuracy</th>
                    <th>Macro F1</th>
                    <th>FPIR / FAR</th>
                    <th>FNIR / FRR</th>
                    <th>Coverage</th>
                    <th>Mean ± Std (P95)</th>
                    <th>SNN Invoc.</th>
                    <th>Spikes</th>
                  </tr>
                </thead>
                <tbody>
                  {modeEntries.map(([name, m]) => (
                    <tr key={name}>
                      <td><code>{name}</code></td>
                      <td className="mono">{(m.accuracy * 100).toFixed(1)}%</td>
                      <td className="mono">{m.f1_macro.toFixed(3)}</td>
                      <td className="mono">{((m.fpir ?? m.far) * 100).toFixed(1)}%</td>
                      <td className="mono">{((m.fnir ?? m.frr) * 100).toFixed(1)}%</td>
                      <td className="mono">{((m.recognition_coverage ?? (1 - m.frr)) * 100).toFixed(1)}%</td>
                      <td className="mono">{m.avg_latency_ms} ± {m.std_latency_ms ?? 0} ({m.p95_latency_ms} ms)</td>
                      <td className="mono">{(m.snn_invocation_rate * 100).toFixed(1)}%</td>
                      <td className="mono">{m.mean_spike_activity}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="soc-grid-2">
            <div className="soc-panel">
              <h3 className="soc-panel-title" style={{ marginBottom: '0.75rem' }}>Accuracy (%) by Architecture</h3>
              <div style={{ width: '100%', height: 220 }}>
                <ResponsiveContainer>
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="name" stroke="#94a3b8" fontSize={11} />
                    <YAxis stroke="#94a3b8" fontSize={11} domain={[0, 100]} />
                    <Tooltip contentStyle={{ background: '#0b0f17', border: '1px solid #1e293b' }} />
                    <Bar dataKey="accuracyPct" fill="#3b82f6" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="soc-panel">
              <h3 className="soc-panel-title" style={{ marginBottom: '0.75rem' }}>Recognition-Head Latency (ms)</h3>
              <div style={{ width: '100%', height: 220 }}>
                <ResponsiveContainer>
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="name" stroke="#94a3b8" fontSize={11} />
                    <YAxis stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={{ background: '#0b0f17', border: '1px solid #1e293b' }} />
                    <Bar dataKey="latencyMs" fill="#14b8a6" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </>
      )}

      <div className="soc-grid-2">
        <div className="soc-panel">
          <h3 className="soc-panel-title" style={{ marginBottom: '0.75rem' }}>SNN Training Controls</h3>
          <form onSubmit={handleTrain} style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
            <div style={{ display: 'flex', gap: '0.6rem' }}>
              <label style={{ flex: 1, fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                Epochs
                <input className="soc-input" style={{ width: '100%', marginTop: 4 }} type="number" min={10} max={1000} value={trainForm.epochs} onChange={(e) => setTrainForm({ ...trainForm, epochs: Number(e.target.value) })} />
              </label>
              <label style={{ flex: 1, fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                Batch Size
                <input className="soc-input" style={{ width: '100%', marginTop: 4 }} type="number" min={8} max={256} value={trainForm.batch_size} onChange={(e) => setTrainForm({ ...trainForm, batch_size: Number(e.target.value) })} />
              </label>
              <label style={{ flex: 1, fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                Learning Rate
                <input className="soc-input" style={{ width: '100%', marginTop: 4 }} type="number" step="0.0005" value={trainForm.learning_rate} onChange={(e) => setTrainForm({ ...trainForm, learning_rate: Number(e.target.value) })} />
              </label>
            </div>
            <input className="soc-input" placeholder="Experiment notes..." value={trainForm.notes} onChange={(e) => setTrainForm({ ...trainForm, notes: e.target.value })} />
            <button type="submit" className="soc-btn primary">Queue SNN Training</button>
          </form>
        </div>

        <div className="soc-panel">
          <h3 className="soc-panel-title" style={{ marginBottom: '0.75rem' }}>Checkpoint Registry & Rollback ({models.length})</h3>
          <div className="soc-table-wrap">
            <table className="soc-table">
              <thead><tr><th>Version</th><th>Train Acc</th><th>Classes</th><th>Status</th><th></th></tr></thead>
              <tbody>
                {models.map((m) => (
                  <tr key={m.id}>
                    <td><code>{m.version}</code></td>
                    <td>{(m.accuracy * 100).toFixed(1)}%</td>
                    <td>{m.num_classes}</td>
                    <td>{m.is_active ? <span className="soc-badge ok">Active</span> : <span className="soc-badge muted">Archived</span>}</td>
                    <td>
                      {!m.is_active && (
                        <button className="soc-btn" style={{ padding: '0.2rem 0.5rem' }} onClick={() => handleActivate(m.id)}>Activate</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
};

export default ModelLabPage;

