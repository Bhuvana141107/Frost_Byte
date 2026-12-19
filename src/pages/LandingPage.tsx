import { motion } from 'framer-motion';
import {
  Activity,
  ArrowRight,
  BarChart3,
  Bot,
  Cloud,
  Compass,
  Cpu,
  Database,
  GitCompare,
  Layers,
  Lock,
  MapPin,
  Menu,
  ShieldCheck,
  Snowflake,
  Sparkles,
  ThermometerSnowflake,
  TrendingDown,
  Wind,
  X,
} from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Area, AreaChart, ResponsiveContainer } from 'recharts';
import { BrandLogo } from '../components/common/BrandLogo';
import { DemoModeBanner } from '../components/common/DemoModeBanner';

const HERO_MINI_FORECAST = [
  { t: '6a', aqi: 102 },
  { t: '7a', aqi: 91 },
  { t: '8a', aqi: 74 },
  { t: '9a', aqi: 62 },
  { t: '10a', aqi: 66 },
  { t: '11a', aqi: 79 },
  { t: '12p', aqi: 94 },
  { t: '1p', aqi: 108 },
];


const AWS_STACK = [
  {
    name: 'AWS Amplify',
    role: 'Frontend Hosting & CI/CD',
    desc: 'Global edge delivery and branch-based deployments for the React + TypeScript interface.',
    icon: Cloud,
  },
  {
    name: 'Amazon API Gateway',
    role: 'Managed REST API Layer',
    desc: 'Secure, throttled endpoints (/stations, /air-quality, /recommendations) with Cognito authorizers.',
    icon: Layers,
  },
  {
    name: 'AWS Lambda',
    role: 'Prediction & Recommendation Engine',
    desc: 'Serverless compute evaluating consecutive hourly forecast windows and pollutant trends.',
    icon: Cpu,
  },
  {
    name: 'Amazon DynamoDB',
    role: 'Low-Latency Telemetry Store',
    desc: 'Single-digit millisecond storage for station metadata, observations, and user preferences.',
    icon: Database,
  },
  {
    name: 'Amazon Location Service',
    role: 'AWS-Native Geospatial Maps',
    desc: 'Interactive monitoring station maps, spatial search, and regional bounding without third-party trackers.',
    icon: MapPin,
  },
  {
    name: 'Amazon Cognito',
    role: 'Identity & Access Control',
    desc: 'Standards-based user pools, JWT tokens, and secure authentication workflows.',
    icon: Lock,
  },
];

export function LandingPage() {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  return (
    <div id="home" className="min-h-screen bg-[#F7FAFC] text-[#183448] selection:bg-[#397FA8]/30">
      {/* Sticky Navigation Bar */}
      <header className="sticky top-0 z-50 border-b border-[#E3EBF0] bg-white/85 backdrop-blur-xl">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
          <BrandLogo to="/" />

          <nav className="hidden md:flex items-center gap-7 text-sm text-[#183448]">
            <a href="#home" className="hover:text-[#183448] transition">
              Home
            </a>
            <a href="#features" className="hover:text-[#183448] transition">
              Features
            </a>
            <a href="#how-it-works" className="hover:text-[#183448] transition">
              How It Works
            </a>
            <a href="#technology" className="hover:text-[#183448] transition">
              Technology
            </a>
            <a href="#about" className="hover:text-[#183448] transition">
              About
            </a>
          </nav>

          <div className="hidden md:flex items-center gap-3">
            <Link
              to="/login"
              className="rounded-xl px-4 py-2 text-sm font-medium text-[#183448] hover:text-[#183448] transition"
            >
              Sign In
            </Link>
            <Link
              to="/dashboard"
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#397FA8] hover:bg-[#2F6D91] px-4 py-2 text-sm font-semibold text-white shadow-[0_0_24px_-4px_rgba(57,127,168,0.55)] hover:brightness-110 transition"
            >
              Explore Dashboard
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>

          <button
            type="button"
            onClick={() => setMobileNavOpen((o) => !o)}
            className="md:hidden rounded-lg p-2 text-[#183448] hover:bg-[#EAF4FA]"
            aria-label="Toggle mobile menu"
          >
            {mobileNavOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>

        {mobileNavOpen && (
          <div className="md:hidden border-t border-[#E3EBF0] bg-white px-4 py-4 space-y-3">
            <div className="flex flex-col space-y-2 text-sm text-[#183448]">
              <a href="#home" onClick={() => setMobileNavOpen(false)} className="py-1.5">
                Home
              </a>
              <a href="#features" onClick={() => setMobileNavOpen(false)} className="py-1.5">
                Features
              </a>
              <a href="#how-it-works" onClick={() => setMobileNavOpen(false)} className="py-1.5">
                How It Works
              </a>
              <a href="#technology" onClick={() => setMobileNavOpen(false)} className="py-1.5">
                Technology
              </a>
              <a href="#about" onClick={() => setMobileNavOpen(false)} className="py-1.5">
                About
              </a>
            </div>
            <div className="pt-2 border-t border-[#E3EBF0] flex flex-col gap-2">
              <Link
                to="/login"
                className="w-full text-center rounded-xl border border-[#E3EBF0] py-2.5 text-sm font-medium text-[#183448]"
              >
                Sign In
              </Link>
              <Link
                to="/dashboard"
                className="w-full text-center rounded-xl bg-[#397FA8] hover:bg-[#2F6D91] py-2.5 text-sm font-semibold text-white"
              >
                Explore Dashboard
              </Link>
            </div>
          </div>
        )}
      </header>

      {/* Hero Section */}
      <section className="relative overflow-hidden atmospheric-grid pt-12 pb-20 lg:pt-20 lg:pb-28">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 relative z-10">
          <div className="mb-8 flex justify-start">
            <DemoModeBanner compact />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 items-center">
            <motion.div
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.45 }}
              className="lg:col-span-6 space-y-6"
            >
              <div className="inline-flex items-center gap-2 rounded-full border border-[#E3EBF0] bg-[#EAF4FA]/70 px-3.5 py-1 text-xs font-medium text-[#183448]">
                <Snowflake className="h-3.5 w-3.5 text-[#397FA8]" />
                <span>Winter Air Quality Intelligence • Powered by AWS</span>
              </div>

              <h1 className="text-4xl sm:text-5xl lg:text-6xl font-semibold tracking-tight text-[#183448] leading-[1.08]">
                The Future of Breathing{' '}
                <span className="text-[#397FA8]">
                  Starts Here.
                </span>
              </h1>

              <p className="text-base sm:text-lg text-[#183448] leading-relaxed max-w-xl">
                Understand the air around you. Discover relatively better outdoor activity windows.
                Make informed decisions about when to step outside.
              </p>

              <p className="text-xs font-medium uppercase tracking-[0.16em] text-[#718493]">
                &ldquo;Don&apos;t Just Check the Air. Know When to Step Outside.&rdquo;
              </p>

              <div className="flex flex-wrap items-center gap-4 pt-2">
                <Link
                  to="/dashboard"
                  className="inline-flex items-center gap-2 rounded-xl bg-[#397FA8] hover:bg-[#2F6D91] px-6 py-3.5 text-sm font-semibold text-white shadow-[0_0_28px_-4px_rgba(57,127,168,0.55)] hover:brightness-110 transition"
                >
                  Explore Air Quality
                  <ArrowRight className="h-4 w-4" />
                </Link>
                <a
                  href="#how-it-works"
                  className="inline-flex items-center gap-2 rounded-xl border border-[#E3EBF0] bg-white px-6 py-3.5 text-sm font-semibold text-[#183448] hover:border-[#397FA8]/50 transition"
                >
                  Discover How It Works
                </a>
              </div>
            </motion.div>

            {/* Floating Air-Quality Dashboard Preview */}
            <motion.div
              initial={{ opacity: 0, y: 24 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.65, delay: 0.12 }}
              className="lg:col-span-6"
            >
              <div className="glass-panel-glow rounded-3xl p-6 space-y-5 relative">
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <p className="text-[11px] uppercase tracking-wider text-[#718493]">
                      Illustrative Dashboard Preview
                    </p>
                    <h2 className="text-base font-semibold text-[#183448] flex items-center gap-1.5 mt-0.5">
                      <MapPin className="h-4 w-4 text-[#183448]" />
                      Northridge Valley (Demo)
                    </h2>
                  </div>
                  <span className="rounded-full border border-amber-400/35 bg-amber-400/10 px-2.5 py-0.5 text-[10px] font-semibold text-amber-700">
                    DEMO DATA
                  </span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  {/* Mini Gauge Card */}
                  <div className="rounded-2xl bg-[#F7FAFC] border border-[#E3EBF0] p-4 flex items-center gap-4">
                    <div className="relative h-20 w-20 flex items-center justify-center shrink-0">
                      <svg viewBox="0 0 80 80" className="h-20 w-20 -rotate-90">
                        <circle
                          cx="40"
                          cy="40"
                          r="32"
                          fill="none"
                          stroke="rgba(148,163,184,0.16)"
                          strokeWidth="7"
                        />
                        <motion.circle
                          cx="40"
                          cy="40"
                          r="32"
                          fill="none"
                          stroke="#F2C94C"
                          strokeWidth="7"
                          strokeDasharray="201"
                          initial={{ strokeDashoffset: 201 }}
                          animate={{ strokeDashoffset: 120 }}
                          transition={{ duration: 1.1, ease: 'easeOut' }}
                          strokeLinecap="round"
                        />
                      </svg>
                      <div className="absolute inset-0 flex flex-col items-center justify-center">
                        <span className="text-xl font-bold tabular-nums text-[#183448]">94</span>
                        <span className="text-[9px] text-[#F2C94C] font-semibold uppercase">
                          Moderate
                        </span>
                      </div>
                    </div>
                    <div className="space-y-1 text-xs">
                      <p className="text-[#718493]">Sample Telemetry</p>
                      <p className="text-[#183448] font-semibold">PM2.5: 32.4 µg/m³</p>
                      <p className="text-[#183448]">PM10: 54.1 µg/m³</p>
                    </div>
                  </div>

                  {/* Mini Forecast Chart */}
                  <div className="rounded-2xl bg-[#F7FAFC] border border-[#E3EBF0] p-4 flex flex-col justify-between">
                    <div className="flex items-center justify-between text-xs mb-1">
                      <span className="text-[#718493]">Hourly Trend</span>
                      <span className="text-[#6EAA91] font-medium inline-flex items-center gap-1">
                        <TrendingDown className="h-3 w-3" /> Improving
                      </span>
                    </div>
                    <div className="h-16 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart data={HERO_MINI_FORECAST}>
                          <defs>
                            <linearGradient id="heroMini" x1="0" y1="0" x2="0" y2="1">
                              <stop offset="5%" stopColor="#397FA8" stopOpacity={0.4} />
                              <stop offset="95%" stopColor="#397FA8" stopOpacity={0} />
                            </linearGradient>
                          </defs>
                          <Area
                            type="monotone"
                            dataKey="aqi"
                            stroke="#397FA8"
                            strokeWidth={2}
                            fill="url(#heroMini)"
                          />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                </div>

                {/* Highlighted Clear Air Window Preview */}
                <div className="rounded-2xl border border-[#397FA8]/35 bg-[#EAF4FA]/70 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="space-y-0.5">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-[#183448] flex items-center gap-1.5">
                      <Sparkles className="h-3.5 w-3.5" />
                      Clear Air Window (Sample)
                    </p>
                    <p className="text-base font-bold text-[#183448]">7:00 AM – 9:00 AM</p>
                    <p className="text-xs text-[#183448]">
                      Relatively lower forecast pollution (Expected AQI: 68)
                    </p>
                  </div>
                  <Link
                    to="/dashboard/clear-air-window"
                    className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-[#397FA8]/15 border border-[#397FA8]/40 px-3.5 py-2 text-xs font-semibold text-[#183448] hover:bg-[#397FA8]/25 transition shrink-0"
                  >
                    View Engine
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </div>
            </motion.div>
          </div>
        </div>
      </section>

      {/* Section A: How It Works */}
      <section id="how-it-works" className="py-20 border-t border-[#E3EBF0] bg-[#EAF4FA]/60">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-12">
          <div className="max-w-2xl space-y-3">
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-[#183448]">
              How It Works
            </p>
            <h2 className="text-3xl sm:text-4xl font-bold text-[#183448]">
              From Raw Telemetry to Actionable Outdoor Timing
            </h2>
            <p className="text-sm sm:text-base text-[#183448]">
              CLEAR AIR WINDOW transforms sensor observations and hourly forecasts into clear,
              honest guidance without overpromising air safety.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {[
              {
                step: '01',
                title: 'Monitor',
                desc: 'Understand current air quality with PM2.5, PM10, AQI readings, and transparent data freshness indicators.',
                icon: Activity,
              },
              {
                step: '02',
                title: 'Predict',
                desc: 'Analyse upcoming hourly pollution trends across 6h, 12h, and 24h horizons as winter dispersion shifts.',
                icon: BarChart3,
              },
              {
                step: '03',
                title: 'Recommend',
                desc: 'Discover relatively better consecutive outdoor activity windows tailored to your activity duration and preferences.',
                icon: Sparkles,
              },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <div
                  key={item.step}
                  className="glass-panel rounded-2xl p-6 space-y-4 hover:border-[#397FA8]/35 transition"
                >
                  <div className="flex items-center justify-between">
                    <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#397FA8]/12 border border-[#397FA8]/30 text-[#183448]">
                      <Icon className="h-5 w-5" />
                    </div>
                    <span className="font-mono text-xs text-[#718493]">STEP {item.step}</span>
                  </div>
                  <h3 className="text-xl font-bold text-[#183448]">{item.title}</h3>
                  <p className="text-sm text-[#183448] leading-relaxed">{item.desc}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Section B: Why Winter Air Quality Matters */}
      <section id="about" className="py-20 border-t border-[#E3EBF0]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-12">
          <div className="max-w-2xl space-y-3">
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-[#397FA8]">
              Why Winter Air Quality Matters
            </p>
            <h2 className="text-3xl sm:text-4xl font-bold text-[#183448]">
              Winter Atmospheric Inversions Trap Pollution Near Ground Level
            </h2>
            <p className="text-sm sm:text-base text-[#183448]">
              Cold winter air and calm winds create shallow atmospheric lids that hold fine
              particulates close to neighborhoods—making timing critical.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
            {[
              {
                title: 'Pollution Accumulation',
                desc: 'Cold, dense air settles in valleys and basins, trapping emissions until daytime warming or wind breaks the inversion.',
                icon: ThermometerSnowflake,
              },
              {
                title: 'PM2.5 & PM10',
                desc: 'Fine particulates (PM2.5) penetrate deep into airways, while coarser PM10 dust spikes near transit corridors.',
                icon: Activity,
              },
              {
                title: 'Weather & Wind Influence',
                desc: 'Even modest increases in wind speed can rapidly disperse trapped winter haze over a 2–3 hour window.',
                icon: Wind,
              },
              {
                title: 'Changing Conditions',
                desc: 'Air quality is not static all day; knowing when levels dip lets you plan walks or runs more thoughtfully.',
                icon: Compass,
              },
            ].map((card) => {
              const Icon = card.icon;
              return (
                <div key={card.title} className="glass-panel rounded-2xl p-5 space-y-3">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#397FA8]/12 text-[#397FA8]">
                    <Icon className="h-5 w-5" />
                  </div>
                  <h3 className="text-base font-bold text-[#183448]">{card.title}</h3>
                  <p className="text-xs text-[#183448] leading-relaxed">{card.desc}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Section C: Smart Intelligence Features */}
      <section id="features" className="py-20 border-t border-[#E3EBF0] bg-[#EAF4FA]/60">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-12">
          <div className="max-w-2xl space-y-3">
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-[#183448]">
              Smart Intelligence Features
            </p>
            <h2 className="text-3xl sm:text-4xl font-bold text-[#183448]">
              Built for Clarity, Transparency & Decision Confidence
            </h2>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {[
              {
                title: 'Air-Quality Monitoring',
                desc: 'Animated AQI gauge with PM2.5, PM10, source attribution, and honest freshness badges.',
                icon: Activity,
              },
              {
                title: 'Interactive Pollution Map',
                desc: 'Powered by Amazon Location Service with coloured station markers and honest unconfigured fallback.',
                icon: MapPin,
              },
              {
                title: 'Hourly AQI Forecasts',
                desc: 'Interactive Recharts curves across 6h, 12h, and 24h horizons with Clear Air Window highlights.',
                icon: BarChart3,
              },
              {
                title: 'Clear Air Window Engine',
                desc: 'Identifies consecutive lower-pollution intervals instead of isolated single-hour dips.',
                icon: Sparkles,
              },
              {
                title: 'Nearby Station Comparisons',
                desc: 'Compare AQI, PM2.5, PM10, distance, and stale-reading flags across stations side by side.',
                icon: GitCompare,
              },
              {
                title: 'Personal Air Assistant',
                desc: 'Activity-aware planning assistant for walking, jogging, cycling, and sensitive-group preferences.',
                icon: Bot,
              },
            ].map((feat) => {
              const Icon = feat.icon;
              return (
                <div
                  key={feat.title}
                  className="glass-panel rounded-2xl p-6 space-y-3 hover:border-[#397FA8]/35 transition"
                >
                  <Icon className="h-5 w-5 text-[#183448]" />
                  <h3 className="text-base font-bold text-[#183448]">{feat.title}</h3>
                  <p className="text-xs sm:text-sm text-[#183448] leading-relaxed">{feat.desc}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Section D: Recommendation Preview */}
      <section className="py-20 border-t border-[#E3EBF0]">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="glass-panel-glow rounded-3xl p-8 sm:p-10 space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-widest text-[#183448]">
                <Sparkles className="h-4 w-4" />
                Recommendation Engine Preview
              </span>
              <span className="rounded-full border border-amber-400/35 bg-amber-400/10 px-3 py-1 text-[11px] font-medium text-amber-700">
                Illustrative Sample Preview
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-12 gap-6 items-center">
              <div className="md:col-span-7 space-y-2">
                <p className="text-xs text-[#397FA8] font-semibold uppercase tracking-wider">
                  Your Better Air Window
                </p>
                <h3 className="text-3xl sm:text-4xl font-semibold text-[#183448]">
                  7:00 AM – 9:00 AM
                </h3>
                <p className="text-sm text-[#183448] leading-relaxed">
                  Relatively lower forecast pollution compared with other available periods.
                  Forecast confidence and data completeness are always surfaced alongside every
                  recommendation.
                </p>
              </div>
              <div className="md:col-span-5 grid grid-cols-2 gap-3">
                <div className="rounded-2xl bg-[#F7FAFC] border border-[#E3EBF0] p-4">
                  <p className="text-[11px] text-[#718493]">Expected AQI</p>
                  <p className="text-3xl font-bold text-[#F2C94C] tabular-nums mt-1">68</p>
                  <p className="text-[11px] text-[#183448] mt-0.5">Moderate</p>
                </div>
                <div className="rounded-2xl bg-[#F7FAFC] border border-[#E3EBF0] p-4">
                  <p className="text-[11px] text-[#718493]">Uncertainty</p>
                  <p className="text-xs font-semibold text-[#183448] mt-1.5">
                    Honest Confidence
                  </p>
                  <p className="text-[11px] text-[#718493] mt-0.5">Never claims 100% safe</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Section E: AWS Technology Architecture */}
      <section id="technology" className="py-20 border-t border-[#E3EBF0] bg-[#EAF4FA]/60">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-12">
          <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
            <div className="max-w-2xl space-y-3">
              <div className="inline-flex items-center gap-2 rounded-full border border-[#397FA8]/30 bg-[#397FA8]/10 px-3 py-1 text-xs font-semibold text-[#183448]">
                <ShieldCheck className="h-3.5 w-3.5" />
                Powered by AWS
              </div>
              <h2 className="text-3xl sm:text-4xl font-bold text-[#183448]">
                Strict AWS-Only Cloud Architecture
              </h2>
              <p className="text-sm sm:text-base text-[#183448]">
                Designed end-to-end on AWS managed services—with optional Amazon S3 historical
                archives, AWS IoT Core sensor ingestion, Amazon EventBridge schedules, and Amazon
                CloudWatch observability.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
            {AWS_STACK.map((aws) => {
              const Icon = aws.icon;
              return (
                <div key={aws.name} className="glass-panel rounded-2xl p-6 space-y-3">
                  <div className="flex items-center gap-3">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#397FA8]/12 border border-[#397FA8]/25 text-[#183448]">
                      <Icon className="h-5 w-5" />
                    </div>
                    <div>
                      <h3 className="text-sm font-bold text-[#183448]">{aws.name}</h3>
                      <p className="text-[11px] text-[#397FA8]">{aws.role}</p>
                    </div>
                  </div>
                  <p className="text-xs text-[#183448] leading-relaxed">{aws.desc}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Section F: Final CTA */}
      <section className="py-20 border-t border-[#E3EBF0]">
        <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 text-center space-y-6">
          <h2 className="text-3xl sm:text-5xl font-semibold text-[#183448]">
            Make Every Outdoor Decision Smarter.
          </h2>
          <p className="text-sm sm:text-base text-[#183448] max-w-xl mx-auto">
            Explore sample winter air-quality telemetry, interactive forecasts, and the Clear Air
            Window recommendation engine right now.
          </p>
          <div className="pt-2">
            <Link
              to="/dashboard"
              className="inline-flex items-center gap-2 rounded-xl bg-[#397FA8] hover:bg-[#2F6D91] px-7 py-4 text-sm font-bold text-white shadow-[0_0_32px_-4px_rgba(57,127,168,0.55)] hover:brightness-110 transition"
            >
              Explore Your Air Quality
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-[#E3EBF0] bg-[#EAF4FA] py-12">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 grid grid-cols-1 md:grid-cols-4 gap-8">
          <div className="md:col-span-2 space-y-3">
            <BrandLogo to="/" />
            <p className="text-xs text-[#718493] max-w-md leading-relaxed">
              CLEAR AIR WINDOW is an AWS-architected winter air-quality intelligence and outdoor
              activity timing platform.
            </p>
            <p className="text-[11px] text-amber-700/90">
              Demo Mode Disclosure: When AWS API Gateway endpoints are not configured, the
              application operates in DEMO MODE using illustrative sample data rather than live
              sensor feeds.
            </p>
          </div>

          <div className="space-y-2 text-xs">
            <h4 className="font-semibold text-[#183448] uppercase tracking-wider">Navigation</h4>
            <div className="flex flex-col space-y-1.5 text-[#718493]">
              <Link to="/dashboard" className="hover:text-[#183448] transition">
                Dashboard Overview
              </Link>
              <Link to="/dashboard/clear-air-window" className="hover:text-[#183448] transition">
                Clear Air Window
              </Link>
              <Link to="/dashboard/map" className="hover:text-[#183448] transition">
                Interactive Air Map
              </Link>
              <Link to="/dashboard/assistant" className="hover:text-[#183448] transition">
                Personal Air Assistant
              </Link>
            </div>
          </div>

          <div className="space-y-2 text-xs">
            <h4 className="font-semibold text-[#183448] uppercase tracking-wider">Architecture</h4>
            <p className="text-[#718493] leading-relaxed">
              Powered by AWS Amplify, API Gateway, Lambda, DynamoDB, Amazon Location Service, and
              Amazon Cognito.
            </p>
            <p className="text-[#718493] pt-2">
              © {new Date().getFullYear()} CLEAR AIR WINDOW.
            </p>
          </div>
        </div>
      </footer>
    </div>
  );
}
