import React, { useCallback, useEffect, useMemo, useState } from 'react';

const MAP_WIDTH = 1200;
const MAP_HEIGHT = 700;
const MAX_VISIBLE = 120;
const GOLDEN_ANGLE = Math.PI * (3 - Math.sqrt(5));

// 冷色（低热）→ 紫 → 炽红（高热）
const HEAT_STOPS = [
  [96, 165, 250],
  [168, 85, 247],
  [239, 68, 68],
];

function getHeat(repo) {
  return Number(repo.heat ?? repo.trending_score ?? 0) || 0;
}

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

function getHeatBounds(repos) {
  if (!repos.length) return { min: 0, max: 1 };
  const values = repos.map((repo) => getHeat(repo));
  const min = Math.min(...values);
  const max = Math.max(...values);
  return { min, max: max > min ? max : min + 1 };
}

function heatRatio(repo, bounds) {
  const min = bounds ? bounds.min : 0;
  const max = bounds ? bounds.max : 1;
  const span = Math.max(max - min, 0.0001);
  return clamp((getHeat(repo) - min) / span, 0, 1);
}

function heatRgb(ratio) {
  const t = clamp(ratio, 0, 1);
  const pos = t * (HEAT_STOPS.length - 1);
  const index = Math.min(Math.floor(pos), HEAT_STOPS.length - 2);
  const fraction = pos - index;
  const from = HEAT_STOPS[index];
  const to = HEAT_STOPS[index + 1];
  return from.map((value, i) => Math.round(value + (to[i] - value) * fraction));
}

function heatColor(ratio) {
  return `rgb(${heatRgb(ratio).join(',')})`;
}

function formatNumber(value) {
  return Number(value || 0).toLocaleString('zh-CN');
}

function formatCompact(value) {
  const num = Number(value || 0);
  if (num >= 1000000) return `${(num / 1000000).toFixed(1)}M`;
  if (num >= 1000) return `${(num / 1000).toFixed(num >= 10000 ? 0 : 1)}k`;
  return String(num);
}

function formatDate(value, withDay = false) {
  if (!value) return '未知';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '未知';
  return withDay
    ? `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
    : `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`;
}

function buildMapNodes(repos, bounds) {
  const cx = MAP_WIDTH / 2;
  const cy = MAP_HEIGHT / 2;
  const sorted = [...repos].sort(
    (a, b) => getHeat(b) - getHeat(a) || Number(b.stars || 0) - Number(a.stars || 0)
  );

  const spread = 45 * Math.min(1, Math.sqrt(120 / Math.max(sorted.length, 1)));
  const nodes = sorted.map((repo, index) => {
    const ratio = heatRatio(repo, bounds);
    const r = 6 + Math.pow(ratio, 0.85) * 38;
    const angle = index * GOLDEN_ANGLE + 0.6;
    const radius = index === 0 ? 0 : 30 + Math.sqrt(index) * spread;
    return {
      ...repo,
      x: cx + Math.cos(angle) * radius,
      y: cy + Math.sin(angle) * radius * 0.66,
      r,
      ratio,
    };
  });

  const padding = 30;
  const iterations = Math.min(100, 50 + Math.floor(nodes.length / 2));

  for (let iter = 0; iter < iterations; iter += 1) {
    for (let i = 0; i < nodes.length; i += 1) {
      const a = nodes[i];
      for (let j = i + 1; j < nodes.length; j += 1) {
        const b = nodes[j];
        let dx = b.x - a.x;
        let dy = b.y - a.y;
        let dist = Math.hypot(dx, dy);
        const minDistance = a.r + b.r + 9;
        if (dist < minDistance) {
          if (dist < 0.001) {
            dx = Math.cos(i + j);
            dy = Math.sin(i + j);
            dist = 1;
          }
          const push = ((minDistance - dist) / dist) * 0.5;
          const offsetX = dx * push;
          const offsetY = dy * push;
          a.x -= offsetX;
          a.y -= offsetY;
          b.x += offsetX;
          b.y += offsetY;
        }
      }
    }
    for (let i = 0; i < nodes.length; i += 1) {
      const node = nodes[i];
      node.x = clamp(node.x, padding + node.r, MAP_WIDTH - padding - node.r);
      node.y = clamp(node.y, padding + node.r, MAP_HEIGHT - padding - node.r);
    }
  }

  return nodes;
}

function StarNode({ node, index, hovered, onEnter, onMove, onLeave, showLabel }) {
  const color = heatColor(node.ratio);
  const radius = hovered ? node.r * 1.09 : node.r;

  return (
    <a
      href={node.url}
      target="_blank"
      rel="noopener noreferrer"
      className="chart-node-link"
      aria-label={`${node.full_name}，热度 ${Math.round(node.ratio * 100)}%，打开 GitHub 仓库`}
      onPointerEnter={(event) => onEnter(node, event)}
      onPointerMove={(event) => onMove(node, event)}
      onPointerLeave={onLeave}
    >
      <g
        transform={`translate(${node.x.toFixed(1)} ${node.y.toFixed(1)})`}
        className={`chart-node ${hovered ? 'is-hovered' : ''}`}
        style={{ '--delay': `${Math.min(index, 45) * 14}ms` }}
      >
        {index < 3 && (
          <circle
            className="node-pulse"
            r={radius + 4}
            fill="none"
            stroke={color}
            strokeWidth="1"
          />
        )}
        <circle
          className="node-glow-outer"
          r={radius * 1.9}
          fill={color}
          opacity={hovered ? 0.14 : 0.05}
        />
        <circle
          className="node-glow-inner"
          r={radius * 1.26}
          fill={color}
          opacity={hovered ? 0.26 : 0.12}
        />
        <circle
          className="node-core"
          r={radius}
          fill={color}
          stroke={hovered ? 'rgba(255,255,255,0.92)' : 'none'}
          strokeWidth={hovered ? 1.3 : 0}
        />
        {showLabel && (
          <text y={node.r + 18} textAnchor="middle" className="chart-node-label">
            {node.name && node.name.length > 24 ? `${node.name.slice(0, 23)}…` : node.name}
          </text>
        )}
        <circle className="node-hit" r={node.r + 10} fill="transparent" pointerEvents="all" />
      </g>
    </a>
  );
}

function StarMap({ repos, bounds, hoveredId, onEnter, onMove, onLeave }) {
  const nodes = useMemo(() => buildMapNodes(repos, bounds), [repos, bounds]);
  const labelIds = useMemo(() => {
    const top = [...nodes].sort((a, b) => getHeat(b) - getHeat(a)).slice(0, 10);
    return new Set(top.map((node) => node.github_id));
  }, [nodes]);

  const centerX = MAP_WIDTH / 2;
  const centerY = MAP_HEIGHT / 2;
  const orbitRadii = [160, 300, 440, 560];

  return (
    <svg
      className={`chart-svg ${hoveredId ? 'has-hover' : ''}`}
      viewBox={`0 0 ${MAP_WIDTH} ${MAP_HEIGHT}`}
      role="img"
      aria-label="AI 项目星图：圆点越大越红表示热度越高，悬浮查看详情"
    >
      <defs>
        <radialGradient id="center-glow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.055" />
          <stop offset="60%" stopColor="#ffffff" stopOpacity="0.015" />
          <stop offset="100%" stopColor="#ffffff" stopOpacity="0" />
        </radialGradient>
      </defs>

      <ellipse cx={centerX} cy={centerY} rx={560} ry={360} fill="url(#center-glow)" />

      {orbitRadii.map((radius, index) => (
        <ellipse
          key={radius}
          cx={centerX}
          cy={centerY}
          rx={radius}
          ry={radius * 0.66}
          className="orbit-ring"
          opacity={1 - index * 0.2}
        />
      ))}

      {nodes.map((node, index) => (
        <StarNode
          key={node.github_id}
          node={node}
          index={index}
          hovered={hoveredId === node.github_id}
          showLabel={labelIds.has(node.github_id)}
          onEnter={onEnter}
          onMove={onMove}
          onLeave={onLeave}
        />
      ))}
    </svg>
  );
}

function Tooltip({ repo, position, bounds }) {
  if (!repo) return null;
  const ratio = heatRatio(repo, bounds);
  const color = heatColor(ratio);
  const viewportWidth = typeof window !== 'undefined' ? window.innerWidth : 1280;
  const viewportHeight = typeof window !== 'undefined' ? window.innerHeight : 800;
  const width = Math.min(380, Math.max(260, viewportWidth - 24));
  const left = clamp(position.x + 22, 12, Math.max(12, viewportWidth - width - 12));
  const top = clamp(position.y + 22, 12, Math.max(12, viewportHeight - 380));
  const summary = repo.description_zh || repo.description || '暂无中文简介';

  return (
    <div className="tooltip" style={{ left, top, width }}>
      <div className="tooltip-head">
        <span className="tooltip-rank">#{String(repo.rank || '-').padStart(2, '0')}</span>
        {repo.is_breakout && <span className="tooltip-badge">黑马</span>}
        <span className="tooltip-name">{repo.full_name}</span>
      </div>
      <div className="tooltip-heat">
        <span className="heat-dot" style={{ background: color, boxShadow: `0 0 10px ${color}` }} />
        <span className="tooltip-heat-value">热度 {Math.round(getHeat(repo))}</span>
        <span className="tooltip-heat-bar">
          <span style={{ width: `${Math.round(ratio * 100)}%`, background: color }} />
        </span>
      </div>
      {repo.categories && repo.categories.length > 0 && (
        <div className="tooltip-categories">
          {repo.categories.map((item) => (
            <span key={item} className="category-tag">
              {item}
            </span>
          ))}
        </div>
      )}
      <p className="tooltip-summary">{summary}</p>
      {repo.description && repo.description !== summary && (
        <p className="tooltip-original">{repo.description}</p>
      )}
      <div className="tooltip-stats">
        <div>
          <strong>{formatNumber(repo.stars)}</strong>
          <span>Stars</span>
        </div>
        <div>
          <strong className={repo.daily_stars > 0 ? 'is-up' : ''}>
            {repo.daily_stars > 0 ? `+${formatNumber(repo.daily_stars)}` : '—'}
          </strong>
          <span>今日新增</span>
        </div>
        <div>
          <strong>{formatNumber(repo.forks)}</strong>
          <span>Forks</span>
        </div>
        <div>
          <strong>{repo.language || 'Unknown'}</strong>
          <span>语言</span>
        </div>
      </div>
      <div className="tooltip-meta">
        <span>创建于 {formatDate(repo.created_at, true)}</span>
        <span>·</span>
        <span>日均 {formatNumber(Math.round(repo.stars_per_day || 0))} Stars</span>
      </div>
      {repo.topics && repo.topics.length > 0 && (
        <div className="tooltip-topics">
          {repo.topics.slice(0, 6).map((topic) => (
            <span key={topic} className="topic-tag">
              {topic}
            </span>
          ))}
        </div>
      )}
      <div className="tooltip-hint">点击圆点打开 GitHub 仓库 ↗</div>
    </div>
  );
}

function App() {
  const [repos, setRepos] = useState([]);
  const [updatedAt, setUpdatedAt] = useState('');
  const [dailyReport, setDailyReport] = useState(null);
  const [trends, setTrends] = useState(null);
  const [category, setCategory] = useState('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [language, setLanguage] = useState('all');
  const [hover, setHover] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      setLoading(true);
      setError('');
      try {
        const url = new URL('./data/repos.json', window.location.href);
        url.searchParams.set('v', String(Date.now()));
        const response = await fetch(url.toString(), { cache: 'no-store' });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const payload = await response.json();
        if (cancelled) return;
        setRepos(Array.isArray(payload.repos) ? payload.repos : []);
        setUpdatedAt(payload.updated_at || '');
        setDailyReport(payload.daily_report || null);
        setTrends(payload.trends || null);
        setLoading(false);
      } catch (loadError) {
        if (cancelled) return;
        console.error('加载数据失败:', loadError);
        setError('数据加载失败，请稍后重试。');
        setLoading(false);
      }
    };
    load();
    return () => {
      cancelled = true;
    };
  }, [reloadKey]);

  const languages = useMemo(() => {
    const set = new Set(repos.map((repo) => repo.language).filter(Boolean));
    return Array.from(set).sort((a, b) => a.localeCompare(b));
  }, [repos]);

  const categories = useMemo(() => {
    const order = ['AI 框架', 'AI 产品', 'AI 配套', '基础设施', '模型与研究', '多模态', 'AI 应用'];
    const set = new Set(repos.flatMap((repo) => repo.categories || []));
    return order.filter((item) => set.has(item)).concat([...set].filter((item) => !order.includes(item)));
  }, [repos]);

  const filteredRepos = useMemo(() => {
    const keyword = query.trim().toLowerCase();
    return repos
      .filter((repo) => {
        if (category !== 'all' && !(repo.categories || []).includes(category)) return false;
        if (language !== 'all' && repo.language !== language) return false;
        if (!keyword) return true;
        const haystack = [
          repo.full_name,
          repo.description,
          repo.description_zh,
          ...(repo.topics || []),
        ]
          .join(' ')
          .toLowerCase();
        return haystack.includes(keyword);
      })
      .slice(0, MAX_VISIBLE);
  }, [repos, query, language, category]);

  const heatBounds = useMemo(() => getHeatBounds(filteredRepos), [filteredRepos]);

  const handleEnter = useCallback((repo, event) => {
    setHover({ repo, x: event.clientX, y: event.clientY });
  }, []);

  const handleMove = useCallback((repo, event) => {
    setHover({ repo, x: event.clientX, y: event.clientY });
  }, []);

  const handleLeave = useCallback(() => {
    setHover(null);
  }, []);

  const stats = useMemo(() => {
    if (!repos.length) return null;
    const sortedByHeat = [...repos].sort(
      (a, b) => getHeat(b) - getHeat(a) || Number(b.stars || 0) - Number(a.stars || 0)
    );
    const topRepo = sortedByHeat[0];
    const totalStars = repos.reduce((sum, repo) => sum + (Number(repo.stars) || 0), 0);
    const totalDailyStars = repos.reduce((sum, repo) => sum + (Number(repo.daily_stars) || 0), 0);

    const fastDaily = repos
      .filter((repo) => Number(repo.daily_stars) > 0)
      .sort(
        (a, b) =>
          Number(b.daily_stars) - Number(a.daily_stars) ||
          Number(b.stars || 0) - Number(a.stars || 0)
      );
    const fastWeekly = repos
      .filter((repo) => Number(repo.weekly_avg_stars) > 0)
      .sort(
        (a, b) =>
          Number(b.weekly_avg_stars) - Number(a.weekly_avg_stars) ||
          Number(b.stars || 0) - Number(a.stars || 0)
      );
    const growthMode = fastDaily.length ? 'daily' : fastWeekly.length ? 'weekly' : 'none';
    const fastSource = growthMode === 'daily' ? fastDaily : growthMode === 'weekly' ? fastWeekly : [];
    const fastGrowing = fastSource.slice(0, 3).map((repo) => ({
      full_name: repo.full_name,
      url: repo.url,
      stars: Number(repo.stars) || 0,
      value:
        growthMode === 'daily'
          ? Number(repo.daily_stars) || 0
          : Number(repo.weekly_avg_stars) || 0,
    }));
    const hasDaily = growthMode === 'daily';
    const hasWeekly = growthMode === 'weekly';
    const hasGrowth = growthMode !== 'none';
    const growthRepo = fastGrowing[0] || null;
    const growthValue = growthRepo ? Math.round(growthRepo.value) : 0;
    const growthLabel = hasDaily
      ? `今日 +${formatNumber(growthValue)} Stars`
      : hasWeekly
        ? `日均 +${formatNumber(growthValue)} Stars`
        : '首次采集，明日开始统计日增';

    const recentCutoff = Date.now() - 30 * 86400000;
    const newRepos = repos.filter((repo) => {
      const created = Date.parse(repo.created_at || '');
      return Number.isFinite(created) && created >= recentCutoff;
    }).length;

    const topicCounts = new Map();
    const languageCounts = new Map();
    for (const repo of repos) {
      for (const topic of repo.topics || []) {
        topicCounts.set(topic, (topicCounts.get(topic) || 0) + 1);
      }
      if (repo.language && repo.language !== 'Unknown') {
        languageCounts.set(repo.language, (languageCounts.get(repo.language) || 0) + 1);
      }
    }
    const topTopics = [...topicCounts.entries()]
      .sort((a, b) => b[1] - a[1])
      .slice(0, 4)
      .map(([topic]) => topic);
    const topLanguage =
      [...languageCounts.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] || 'Unknown';

    const breakoutTop = repos
      .filter((repo) => Number(repo.breakout_score) > 0)
      .sort(
        (a, b) =>
          Number(b.breakout_score) - Number(a.breakout_score) ||
          Number(b.stars_per_day || 0) - Number(a.stars_per_day || 0)
      )
      .slice(0, 3)
      .map((repo) => ({
        full_name: repo.full_name,
        url: repo.url,
        stars: Number(repo.stars) || 0,
        stars_per_day: Number(repo.stars_per_day) || 0,
        daily_stars: Number(repo.daily_stars) || 0,
        breakout_score: Number(repo.breakout_score) || 0,
      }));

    return {
      topRepo,
      growthRepo,
      fastGrowing,
      breakoutTop,
      growthMode,
      growthValue,
      totalStars,
      totalDailyStars,
      hasDaily,
      hasWeekly,
      hasGrowth,
      growthLabel,
      newRepos,
      topTopics,
      topLanguage,
    };
  }, [repos]);

  const briefText = useMemo(() => {
    if (!stats) return '';
    const topZh = (stats.topRepo.description_zh || '').trim();
    const topIntro = topZh
      ? `，${topZh.length > 46 ? `${topZh.slice(0, 46)}…` : topZh}`
      : '';
    const parts = [
      `今日共收录 ${repos.length} 个 GitHub 热门 AI 项目，累计 ${formatNumber(stats.totalStars)} Stars。`,
      `热度最高的是 ${stats.topRepo.full_name}${topIntro}。`,
    ];
    if (stats.growthMode === 'daily' && stats.fastGrowing.length) {
      const items = stats.fastGrowing
        .map((item) => `${item.full_name}（+${formatNumber(Math.round(item.value))} Stars）`)
        .join('、');
      parts.push(`今日 Star 增长最快的是 ${items}。`);
    } else if (stats.growthMode === 'weekly' && stats.fastGrowing.length) {
      const items = stats.fastGrowing
        .map((item) => `${item.full_name}（日均 +${formatNumber(Math.round(item.value))} Stars）`)
        .join('、');
      parts.push(`近 7 日日均增长最快的是 ${items}。`);
    }
    parts.push(
      `近 30 天新晋项目 ${stats.newRepos} 个，热门方向集中在 ${stats.topTopics.slice(0, 3).join('、') || '人工智能'}。`
    );
    if (stats.growthMode === 'none') {
      parts.push('当前为首次采集基线，明日开始统计每日增长。');
    }
    return parts.join('');
  }, [stats, repos.length]);

  const briefSummary = (dailyReport && dailyReport.summary) || briefText;
  const briefSourceLabel = dailyReport
    ? dailyReport.source === 'deepseek'
      ? 'DeepSeek 生成'
      : dailyReport.source === 'llm'
        ? 'AI 生成'
        : '自动汇总'
    : null;

  const trendTopics = trends
    ? trends.rising_topics?.length
      ? trends.rising_topics
      : trends.hot_topics || []
    : [];
  const trendTerms = trends
    ? trends.rising_terms?.length
      ? trends.rising_terms
      : trends.hot_terms || []
    : [];

  const hasChart = !loading && !error && filteredRepos.length > 0;

  return (
    <div className="app">
      <nav className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true" />
          <span className="brand-name">StarMap</span>
          <span className="brand-sep">/</span>
          <span className="brand-sub">GitHub AI Radar</span>
        </div>
        <div className="topbar-meta">
          <span className="topbar-live">
            <span className="live-dot" />
            每日自动更新
          </span>
          <span className="topbar-date">{updatedAt ? formatDate(updatedAt, true) : '—'}</span>
        </div>
      </nav>

      <header className="hero">
        <div className="hero-copy">
          <p className="eyebrow">GITHUB INTELLIGENCE</p>
          <h1>AI 项目星图</h1>
          <p className="subtitle">
            每日追踪 GitHub 上最火热的 AI 项目，以热度为引力绘制星图。
            <span className="subtitle-em">越热越大，越大越红。</span>
          </p>
        </div>
        <dl className="hero-stats">
          <div>
            <dt>收录项目</dt>
            <dd>{repos.length || '—'}</dd>
          </div>
          <div>
            <dt>累计 Stars</dt>
            <dd>{stats ? formatCompact(stats.totalStars) : '—'}</dd>
          </div>
          <div>
            <dt>今日新增</dt>
            <dd>{stats && stats.totalDailyStars > 0 ? `+${formatCompact(stats.totalDailyStars)}` : '—'}</dd>
          </div>
        </dl>
      </header>

      {!loading && !error && stats && (
        <section className="brief" aria-label="今日 AI 日报">
          <div className="brief-head">
            <p className="eyebrow">DAILY BRIEF</p>
            <h2>今日 AI 日报</h2>
            <p className="brief-date">
              {updatedAt ? formatDate(updatedAt, true) : '—'}
              {briefSourceLabel ? ` · ${briefSourceLabel}` : ''}
            </p>
          </div>
          <div className="brief-body">
            <p className="brief-text">{briefSummary}</p>
            {stats.fastGrowing.length > 0 && (
              <div className="brief-growth">
                <span className="brief-growth-label">
                  {stats.growthMode === 'daily' ? 'Star 增长最快' : '日均增长最快'}
                </span>
                <div className="brief-growth-list">
                  {stats.fastGrowing.map((item) => (
                    <a
                      key={item.full_name}
                      href={item.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="growth-pill"
                    >
                      <span>{item.full_name}</span>
                      <b>
                        +{formatNumber(Math.round(item.value))}
                        {stats.growthMode === 'weekly' ? '/日' : ''}
                      </b>
                    </a>
                  ))}
                </div>
              </div>
            )}
            {(trendTopics.length > 0 || trendTerms.length > 0) && (
              <div className="brief-trends">
                {trendTopics.length > 0 && (
                  <div className="trend-group">
                    <span className="brief-growth-label">热门方向</span>
                    <div className="trend-chips">
                      {trendTopics.slice(0, 5).map((item) => (
                        <button
                          key={item.name}
                          type="button"
                          className="trend-chip"
                          onClick={() => setQuery(item.name)}
                          title={`${item.count} 个项目${item.delta > 0 ? `，较上期 +${item.delta}` : ''}`}
                        >
                          {item.name}
                          <b>{item.count}</b>
                          {item.delta > 0 && <i>↑{item.delta}</i>}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                {trendTerms.length > 0 && (
                  <div className="trend-group">
                    <span className="brief-growth-label">术语升温</span>
                    <div className="trend-chips">
                      {trendTerms.slice(0, 8).map((item) => (
                        <button
                          key={item.term}
                          type="button"
                          className="trend-chip"
                          onClick={() => setQuery(item.term)}
                          title={`${item.count} 个项目${item.delta > 0 ? `，较上期 +${item.delta}` : ''}${
                            item.samples?.length ? `：${item.samples.join('、')}` : ''
                          }`}
                        >
                          {item.label}
                          <b>{item.count}</b>
                          {item.delta > 0 && <i>↑{item.delta}</i>}
                          {item.is_new && <i>NEW</i>}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
            <div className="brief-insights">
              <div>
                <span>热度冠军</span>
                <strong>{stats.topRepo.full_name}</strong>
                <em>{stats.topRepo.language || 'Unknown'} · 热度 {Math.round(getHeat(stats.topRepo))}</em>
              </div>
              <div>
                <span>
                  {stats.growthMode === 'daily'
                    ? '增长最快'
                    : stats.growthMode === 'weekly'
                      ? '日均增长最快'
                      : '增长之星'}
                </span>
                <strong>
                  {stats.growthRepo ? stats.growthRepo.full_name : stats.topRepo.full_name}
                </strong>
                <em>{stats.growthLabel}</em>
              </div>
              <div>
                <span>新晋项目</span>
                <strong>{stats.newRepos} 个</strong>
                <em>近 30 天创建</em>
              </div>
              <div>
                <span>黑马新星</span>
                <strong>{stats.breakoutTop[0]?.full_name || '—'}</strong>
                <em>
                  {stats.breakoutTop[0]
                    ? `日均 ${formatNumber(Math.round(stats.breakoutTop[0].stars_per_day))} Stars · 累计 ${formatCompact(stats.breakoutTop[0].stars)}`
                    : '暂无数据'}
                </em>
              </div>
            </div>
          </div>
        </section>
      )}

      <section className="controls">
        <div className="search-wrap">
          <svg className="search-icon" viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" strokeWidth="1.6" />
            <path d="M16.5 16.5 21 21" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
          </svg>
          <input
            className="search-input"
            type="search"
            placeholder="搜索项目、主题或中文简介"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </div>
        <select
          className="language-select"
          value={category}
          onChange={(event) => setCategory(event.target.value)}
          aria-label="按方向筛选"
        >
          <option value="all">全部方向</option>
          {categories.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
        <select
          className="language-select"
          value={language}
          onChange={(event) => setLanguage(event.target.value)}
          aria-label="按语言筛选"
        >
          <option value="all">全部语言</option>
          {languages.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
        <div className="controls-count">
          {hasChart ? `显示 ${filteredRepos.length} / ${repos.length} 个项目` : ''}
        </div>
      </section>

      <main className="stage">
        {loading && <div className="state-box">正在绘制星图…</div>}
        {!loading && error && (
          <div className="state-box">
            <p>{error}</p>
            <button type="button" className="retry-button" onClick={() => setReloadKey((key) => key + 1)}>
              重新加载
            </button>
          </div>
        )}
        {!loading && !error && filteredRepos.length === 0 && (
          <div className="state-box">没有匹配的项目，试试调整筛选条件。</div>
        )}
        {hasChart && (
          <StarMap
            repos={filteredRepos}
            bounds={heatBounds}
            hoveredId={hover ? hover.repo.github_id : null}
            onEnter={handleEnter}
            onMove={handleMove}
            onLeave={handleLeave}
          />
        )}

        {hasChart && (
          <div className="stage-hud">
            <div className="hud-row hud-top">
              <span className="hud-live">
                <span className="live-dot" />
                LIVE MAP
              </span>
              <span className="hud-note">SORTED BY HEAT</span>
            </div>
            <div className="hud-row hud-bottom">
              <div className="legend">
                <span className="legend-label">低热</span>
                <span className="legend-gradient" />
                <span className="legend-label">高热</span>
                <span className="legend-hint">大小与颜色代表热度</span>
              </div>
              <span className="hud-note">悬浮查看详情 · 点击打开 GitHub</span>
            </div>
          </div>
        )}

      </main>

      {hover && (
        <Tooltip repo={hover.repo} position={{ x: hover.x, y: hover.y }} bounds={heatBounds} />
      )}

      <footer className="footer">
        <span>数据来源 GitHub Search API</span>
        <span className="footer-dot">·</span>
        <span>GitHub Actions 每日构建并发布</span>
      </footer>
    </div>
  );
}

export default App;
