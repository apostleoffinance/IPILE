"use client";

import Link from "next/link";
import { ArrowDown, ArrowUpRight, Check, UserRound, House, UsersRound } from "lucide-react";
import { Wordmark } from "@/components/brand/Wordmark";

const audiences = [
  {
    title: "Individuals",
    tagline: "Your money. Your decisions.",
    description: "Track income, spending, savings and personal financial goals.",
    href: "/get-started",
    image: "https://images.pexels.com/photos/5198250/pexels-photo-5198250.jpeg?auto=compress&cs=tinysrgb&w=1200",
    imageAlt: "An individual reviewing personal finances on a laptop at home",
    preview: "personal",
    icon: UserRound,
    tone: "individual",
  },
  {
    title: "Households",
    tagline: "Shared money. Shared clarity.",
    description: "Coordinate shared expenses, contributions, bills and financial plans.",
    href: "/get-started",
    image: "https://images.pexels.com/photos/30678594/pexels-photo-30678594.jpeg?auto=compress&cs=tinysrgb&w=1200",
    imageAlt: "A couple reviewing their household finances together on a laptop",
    preview: "budget",
    icon: House,
    tone: "household",
  },
  {
    title: "Families",
    tagline: "More responsibilities. One picture.",
    description: "Manage dependants, family obligations, education and long-term goals.",
    href: "/get-started",
    image: "https://images.pexels.com/photos/6994171/pexels-photo-6994171.jpeg?auto=compress&cs=tinysrgb&w=1200",
    imageAlt: "A family gathered together at home planning around a laptop",
    preview: "goals",
    icon: UsersRound,
    tone: "family",
  },
];

const foundations = [
  ["01", "Money clarity", "Know what you have, where it lives and how it moves."],
  ["02", "Planning", "Give your spending, bills and commitments a place in the bigger picture."],
  ["03", "Protection", "Prepare for obligations, build financial resilience and understand what is available after commitments."],
  ["04", "Wealth", "Turn consistent financial decisions into savings, investments and growing net worth."],
  ["05", "Legacy", "Build financial habits, stability and a foundation that can support the next season of life."],
];

const financialAreas = [
  { number: "01", label: "Accounts", href: "/money/accounts", angle: -90, description: "See what you own and where your money lives." },
  { number: "02", label: "Income", href: "/money/income", angle: -45, description: "Understand what comes in and when." },
  { number: "03", label: "Spending", href: "/money/transactions", angle: 0, description: "See how money moves through everyday life." },
  { number: "04", label: "Commitments", href: "/plan/obligations", angle: 45, description: "Keep track of what your money needs to do." },
  { number: "05", label: "Savings", href: "/plan/funds", angle: 90, description: "Set money aside for what matters." },
  { number: "06", label: "Investments", href: "/wealth/investments", angle: 135, description: "Grow and understand your assets." },
  { number: "07", label: "Family", href: "/family", angle: 180, description: "Bring shared responsibilities into view." },
  { number: "08", label: "Goals", href: "/wealth/goals", angle: 225, description: "Connect today's choices to tomorrow's plans." },
];

const responsibilities = [
  "You and your personal finances",
  "Partners and shared responsibilities",
  "Children and dependants",
  "Family obligations and contributions",
  "Shared financial goals",
  "The future you are building",
];

function SectionLabel({ children }: { children: React.ReactNode }) {
  return <p className="ipile-marketing-kicker">{children}</p>;
}

function SectionHeading({ label, title, body }: { label: string; title: string; body?: string }) {
  return (
    <div className="max-w-2xl">
      <SectionLabel>{label}</SectionLabel>
      <h2 className="mt-4 font-display text-4xl leading-tight tracking-tight text-[#050807] md:text-5xl">{title}</h2>
      {body ? <p className="mt-5 text-base leading-8 text-[#737973]">{body}</p> : null}
    </div>
  );
}

function PrimaryLink({ children = "Build your financial foundation", href = "/get-started" }: { children?: React.ReactNode; href?: string }) {
  return <Link href={href} className="ipile-marketing-pill">{children}<ArrowUpRight size={16} aria-hidden="true" /></Link>;
}

export function LandingMockup() {
  return (
    <main className="ipile-marketing min-h-screen">
      <header className="ipile-marketing-nav">
        <Link href="/" aria-label="IPÌLẸ̀ home"><Wordmark size="sm" tone="dark" priority /></Link>
        <nav aria-label="Main navigation">
          <a href="#foundation">Platform</a><a href="#who-its-for">Who it is for</a><a href="#family">Shared finances</a><a href="#preview">Product preview</a>
        </nav>
        <div className="ipile-marketing-nav-actions">
          <Link href="/login" className="ipile-marketing-signin">Sign in</Link>
          <PrimaryLink>Get started</PrimaryLink>
        </div>
        <details className="ipile-marketing-mobile-menu">
          <summary aria-label="Open navigation">☰</summary>
          <nav><a href="#foundation">Platform</a><a href="#who-its-for">Who it is for</a><a href="#family">Shared finances</a><a href="#preview">Product preview</a><Link href="/login">Sign in</Link><Link href="/get-started">Get started</Link></nav>
        </details>
      </header>

      <section className="ipile-marketing-hero">
        <div className="ipile-marketing-hero-copy">
          <p className="ipile-marketing-eyebrow">Your financial life, in one clear picture</p>
          <h1>Bring your financial life<br /><em>into focus.</em></h1>
          <div className="ipile-marketing-actions">
            <PrimaryLink />
            <a href="#how-it-works">See how it works <ArrowDown className="inline h-4 w-4" aria-hidden="true" /></a>
          </div>
          <p className="ipile-marketing-note">Your money. In harmony.</p>
        </div>
        <div className="ipile-marketing-orbit" aria-hidden="true"><span className="orbit-a" /><span className="orbit-b" /><span className="orbit-line" /></div>
        <a className="ipile-marketing-scroll" href="#how-it-works">Scroll to explore</a>
      </section>

      <section className="ipile-marketing-preview" id="preview">
        <div className="ipile-marketing-preview-head"><div><SectionLabel>A window into IPÌLẸ̀</SectionLabel><h2>See your financial picture clearly.</h2></div></div>
        <div className="ipile-marketing-dashboard">
          <div className="dashboard-top"><strong>IPÌLẸ̀ <span>·</span></strong><small>Household workspace　⌄　　◉ Sample profile</small></div>
          <div className="dashboard-body"><aside><b>◫　Overview</b><span>▣　Money</span><span>▤　Planning</span><span>◇　Wealth</span><span>⌁　Insights</span><span>♧　Family</span><span className="settings">⚙　Settings</span></aside>
            <div className="dashboard-main">
              <h3>Good morning.</h3><p className="dashboard-caption">Your financial overview</p>
              <div className="dashboard-overview-grid">
                <article className="dashboard-safe-spend"><small>SAFE TO SPEND</small><strong>₦548,000</strong><p>Available after planned commitments, protection and wealth allocations.</p><div className="dashboard-safe-meta"><span>Monthly income</span><b>₦2.0M</b><span>Committed</span><b>₦1.1M</b></div></article>
                <div className="dashboard-stat-grid">
                  {[["Financial health","82 / 100","On a strong track"],["Net worth","₦4.8M","+8.4% this year"],["Emergency fund","₦900K","3.2 months covered"],["Investments","₦2.1M","Across 4 assets"]].map(([label,value,note]) => <article key={label}><small>{label}</small><strong>{value}</strong><span>{note}</span></article>)}
                </div>
              </div>
              <div className="dashboard-insights-grid">
                <article className="dashboard-panel dashboard-cashflow">
                  <div className="dashboard-panel-heading"><div><h4>Cash flow</h4><p>Income and spending over 6 months</p></div><span>Last 6 months</span></div>
                  <div className="dashboard-chart-wrap">
                    <div className="dashboard-y-labels"><span>₦2.0M</span><span>₦1.0M</span><span>₦0</span></div>
                    <svg viewBox="0 0 600 170" role="img" aria-label="Illustrative six-month cash flow trend showing income above spending" preserveAspectRatio="none">
                      <defs><linearGradient id="cashflow-area" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#0b6556" stopOpacity=".2"/><stop offset="100%" stopColor="#0b6556" stopOpacity="0"/></linearGradient></defs>
                      <path d="M0 42 L120 35 L240 54 L360 28 L480 40 L600 18 L600 160 L0 160 Z" fill="url(#cashflow-area)"/>
                      <path d="M0 42 L120 35 L240 54 L360 28 L480 40 L600 18" fill="none" stroke="#0b6556" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"/>
                      <path d="M0 112 L120 103 L240 118 L360 95 L480 108 L600 88" fill="none" stroke="#c9a45c" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"/>
                      {[0,120,240,360,480,600].map((x,i)=><g key={x}><circle cx={x} cy={[42,35,54,28,40,18][i]} r="4" fill="#0b6556"/><circle cx={x} cy={[112,103,118,95,108,88][i]} r="4" fill="#c9a45c"/></g>)}
                    </svg>
                  </div>
                  <div className="dashboard-chart-months"><span>Jun</span><span>Jul</span><span>Aug</span><span>Sep</span><span>Oct</span><span>Nov</span></div>
                  <div className="dashboard-chart-legend"><span><i className="income-dot"/>Income</span><span><i className="spend-dot"/>Spending</span></div>
                </article>
                <article className="dashboard-panel dashboard-spending">
                  <div className="dashboard-panel-heading"><div><h4>Spending breakdown</h4><p>This month by category</p></div><span>₦620K total</span></div>
                  {[["Housing","₦220K",82],["Food","₦145K",62],["Transport","₦90K",42],["Family","₦85K",38],["Lifestyle","₦80K",34]].map(([label,value,width])=><div className="dashboard-spend-row" key={label}><div><span>{label}</span><b>{value}</b></div><i><span style={{width:width+"%"}}/></i></div>)}
                </article>
              </div>
              <div className="dashboard-lower">
                <article><div className="dashboard-panel-heading"><div><h4>Upcoming obligations</h4><p>Plan ahead for what is due</p></div><span>View plan ↗</span></div>{[["University fees","Due in 18 days","₦450,000"],["Parents’ rent","Due in 42 days","₦320,000"],["Utilities","Due in 7 days","₦65,000"]].map(([label,value,amount])=><div className="dashboard-obligation" key={label}><div><span>{label}</span><small>{value}</small></div><b>{amount}</b></div>)}</article>
                <article><div className="dashboard-panel-heading"><div><h4>Goals & attention</h4><p>What needs your attention</p></div><span>2 on track</span></div><div className="dashboard-goal"><div><span>Relocation fund</span><b>68%</b></div><i><span style={{width:"68%"}}/></i><small>₦1.36M of ₦2.0M target</small></div><div className="dashboard-goal"><div><span>Emergency fund</span><b>75%</b></div><i><span style={{width:"75%"}}/></i><small>Food spending is approaching its budget</small></div></article>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="ipile-marketing-section" id="how-it-works">
        <div className="ipile-marketing-intro">
          <div><SectionLabel>The whole picture</SectionLabel><h2>Your financial life is connected.<br />Your money shouldn&apos;t feel scattered.</h2></div>

        </div>
        <div className="ipile-financial-orbit" id="whole-picture" aria-label="Eight connected areas of your financial life">
          <div className="ipile-orbit-stage">
            <svg className="ipile-orbit-lines" viewBox="0 0 800 620" role="img" aria-label="Eight financial areas connected around one central financial life">
              <circle className="ipile-orbit-track" cx="400" cy="310" r="226" />
              <circle className="ipile-orbit-pulse" cx="400" cy="310" r="226" />
              <g className="ipile-orbit-spokes">
                <path d="M400 310 L400 84 M400 310 L560 150 M400 310 L626 310 M400 310 L560 470 M400 310 L400 536 M400 310 L240 470 M400 310 L174 310 M400 310 L240 150" />
              </g>
            </svg>
            <div className="ipile-orbit-core">
              <span>IPÌLẸ̀</span>
              <strong>Your financial<br />life.</strong>
              <small>One connected picture</small>
            </div>
            {financialAreas.map((item, index) => (
              <Link
                key={item.number}
                href={item.href}
                className="ipile-orbit-node"
                style={{ "--node-x": ["50%","70%","78.25%","70%","50%","30%","21.75%","30%"][index], "--node-y": ["13.55%","24.2%","50%","75.8%","86.45%","75.8%","50%","24.2%"][index] } as React.CSSProperties}
                aria-label={`Explore ${item.label}: ${item.description}`}
              >
                <span className="ipile-orbit-node-number">{item.number}</span>
                <span className="ipile-orbit-node-label">{item.label}</span>
                <span className="ipile-orbit-node-description">{item.description}</span>
              </Link>
            ))}
          </div>
          <p className="ipile-orbit-caption">Eight areas. One financial life. Start anywhere.</p>
        </div>
      </section>

      <section className="ipile-pillars-section" id="foundation">
        <div className="ipile-pillars-heading">
          <SectionLabel>Three connected areas</SectionLabel>
          <h2>Know your money. Plan what matters.<br />Build your wealth.</h2>
        </div>

        <div className="ipile-architecture" aria-label="Money, Plan and Wealth are three independent, connected areas of IPÌLẸ̀">
          <article className="ipile-architecture-plane ipile-plane-money">
            <div className="ipile-plane-content">
              <span className="ipile-plane-icon" aria-hidden="true">◫</span>
              <h3>Money</h3>
              <p className="ipile-plane-tagline">Understand your financial position.</p>
              <div className="ipile-mini-snapshot">
                <div className="ipile-mini-snapshot-top"><span>Total balance</span><b>+6.8% ↗</b></div>
                <strong>₦4,820,000</strong>
                <svg viewBox="0 0 320 70" role="img" aria-label="Illustrative upward balance trend">
                  <path d="M0 54 C25 48 32 54 55 43 S91 49 115 36 S153 43 180 29 S215 34 239 21 S280 25 320 6" fill="none" stroke="#075b4c" strokeWidth="2.5" strokeLinecap="round"/>
                  <path d="M0 54 C25 48 32 54 55 43 S91 49 115 36 S153 43 180 29 S215 34 239 21 S280 25 320 6 L320 70 L0 70Z" fill="url(#moneyTrendFill)" opacity=".18"/>
                  <defs><linearGradient id="moneyTrendFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#075b4c"/><stop offset="100%" stopColor="#075b4c" stopOpacity="0"/></linearGradient></defs>
                </svg>
              </div>
              <Link href="/money" className="ipile-plane-link">Explore Money <ArrowUpRight size={16} aria-hidden="true"/></Link>
            </div>
          </article>

          <article className="ipile-architecture-plane ipile-plane-plan">
            <div className="ipile-plane-content">
              <span className="ipile-plane-icon" aria-hidden="true">▦</span>
              <h3>Plan</h3>
              <p className="ipile-plane-tagline">Give your resources direction.</p>
              <div className="ipile-mini-snapshot ipile-plan-snapshot">
                <div className="ipile-mini-snapshot-top"><span>Budget allocation</span><strong>₦2,000,000</strong></div>
                <div className="ipile-budget-track"><i/><i/><i/></div>
                <div className="ipile-budget-legend"><span>Housing 40%</span><span>Food 25%</span><span>Others 35%</span></div>
                <div className="ipile-mini-obligation"><span aria-hidden="true">▣</span><div><strong>Upcoming obligation</strong><small>University fees · Due in 12 days</small></div><b>₦450,000</b></div>
              </div>
              <Link href="/plan" className="ipile-plane-link">Explore Plan <ArrowUpRight size={16} aria-hidden="true"/></Link>
            </div>
          </article>

          <article className="ipile-architecture-plane ipile-plane-wealth">
            <div className="ipile-plane-content">
              <span className="ipile-plane-icon" aria-hidden="true">▥</span>
              <h3>Wealth</h3>
              <p className="ipile-plane-tagline">Build your financial future.</p>
              <div className="ipile-mini-snapshot">
                <div className="ipile-mini-snapshot-top"><span>Portfolio value</span><b>+12.4% ↗</b></div>
                <strong>₦12,500,000</strong>
                <svg viewBox="0 0 320 70" role="img" aria-label="Illustrative upward portfolio trend">
                  <path d="M0 56 C30 47 40 51 68 40 S105 47 132 32 S170 41 198 25 S238 34 264 17 S296 18 320 5" fill="none" stroke="#075b4c" strokeWidth="2.5" strokeLinecap="round"/>
                  <path d="M0 56 C30 47 40 51 68 40 S105 47 132 32 S170 41 198 25 S238 34 264 17 S296 18 320 5 L320 70 L0 70Z" fill="url(#wealthTrendFill)" opacity=".18"/>
                  <defs><linearGradient id="wealthTrendFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#075b4c"/><stop offset="100%" stopColor="#075b4c" stopOpacity="0"/></linearGradient></defs>
                </svg>
              </div>
              <Link href="/wealth" className="ipile-plane-link">Explore Wealth <ArrowUpRight size={16} aria-hidden="true"/></Link>
            </div>
          </article>
        </div>
        <p className="ipile-pillars-caption">Three independent areas. One more complete financial picture.</p>
      </section>

      <section className="ipile-audience-section" id="who-its-for">
        <div className="ipile-audience-heading">
          <SectionLabel>Built for real life</SectionLabel>
          <h2>Built for the way you live.</h2>
          <p>Whether you manage money on your own, share finances with a partner,<br className="hidden md:block"/> or support a family, IPÌLẸ̀ helps bring everything together.</p>
        </div>
        <div className="ipile-audience-grid">
          {audiences.map((item) => {
            const AudienceIcon = item.icon;
            return (
              <article className={`ipile-audience-card ipile-audience-${item.tone}`} key={item.title}>
                <div className="ipile-audience-media">
                  <img src={item.image} alt={item.imageAlt} loading="lazy" />
                  <div className="ipile-audience-media-shade" />
                  {item.preview === "personal" ? (
                    <div className="ipile-audience-mini ipile-preview-personal">
                      <span>My Finances</span>
                      <strong>₦4,820,000 <em>↗ 6.8%</em></strong>
                      <svg viewBox="0 0 180 58" role="img" aria-label="Illustrative personal finance trend chart">
                        <defs><linearGradient id="personalChartFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#178b68" stopOpacity=".28"/><stop offset="100%" stopColor="#178b68" stopOpacity="0"/></linearGradient></defs>
                        <path d="M2 48 C18 42 22 45 36 39 S57 42 72 32 S92 38 108 25 S128 30 143 17 S162 20 178 5 L178 56 L2 56Z" fill="url(#personalChartFill)"/>
                        <path d="M2 48 C18 42 22 45 36 39 S57 42 72 32 S92 38 108 25 S128 30 143 17 S162 20 178 5" fill="none" stroke="#168260" strokeWidth="2.4" strokeLinecap="round"/>
                      </svg>
                    </div>
                  ) : item.preview === "budget" ? (
                    <div className="ipile-audience-mini ipile-preview-budget">
                      <span>Household Budget</span>
                      <div className="ipile-budget-preview-body">
                        <div className="ipile-budget-donut" role="img" aria-label="Budget breakdown: Housing 40%, Food 25%, Others 35%"/>
                        <ul><li><i/>Housing <b>40%</b></li><li><i/>Food <b>25%</b></li><li><i/>Others <b>35%</b></li></ul>
                      </div>
                    </div>
                  ) : (
                    <div className="ipile-audience-mini ipile-preview-goals">
                      <span>◎ Family Goals</span>
                      <div className="ipile-goal-row"><b>Education</b><strong>72%</strong><i><span style={{width:"72%"}}/></i></div>
                      <div className="ipile-goal-row"><b>Home Purchase</b><strong>45%</strong><i><span style={{width:"45%"}}/></i></div>
                    </div>
                  )}
                </div>
                <div className="ipile-audience-copy">
                  <span className="ipile-audience-icon"><AudienceIcon size={21} strokeWidth={1.8} aria-hidden="true" /></span>
                  <h3>{item.title}</h3>
                  <p>{item.tagline}</p>
                  <div className="ipile-audience-description">{item.description}</div>
                  <Link href={item.href} className="ipile-audience-link">Explore {item.title} <ArrowUpRight size={17} aria-hidden="true" /></Link>
                </div>
              </article>
            );
          })}
        </div>
      </section>

      <section className="ipile-marketing-split" id="family">
        <div className="ipile-marketing-visual"><div className="visual-glow" /><article><small>THE PEOPLE BEHIND THE NUMBERS</small><strong>Money is personal.</strong><small>Financial life can be shared.</small><hr /><footer><span>IPÌLẸ̀ FINANCIAL FOUNDATION</span><span>02 / 05</span></footer></article></div>
        <div className="ipile-marketing-split-copy">
          <SectionLabel>The people behind the numbers</SectionLabel>
          <h2>Money is personal.<br />Financial life can be shared.</h2>
          <ul className="mt-6 space-y-3 text-sm text-[#505750]">{responsibilities.map((item) => <li key={item} className="flex items-center gap-3"><Check size={16} className="text-[#003d35]" aria-hidden="true" />{item}</li>)}</ul>
        </div>
      </section>

      <section className="px-6 py-20 md:px-12 md:py-28">
        <div className="mx-auto grid max-w-7xl gap-12 lg:grid-cols-[.8fr_1.2fr]">
          <SectionHeading label="Underneath it all" title="A clearer foundation for every stage of your financial life." />
          <div className="border-t border-[#dcded8]">{foundations.map(([number, title, body]) => <article key={number} className="grid grid-cols-[42px_1fr] gap-4 border-b border-[#dcded8] py-6"><span className="pt-1 text-xs tracking-[.18em] text-[#b28c4b]">{number}</span><div><h3 className="font-display text-2xl text-[#050807]">{title}</h3><p className="mt-2 max-w-lg text-sm leading-7 text-[#737973]">{body}</p></div></article>)}</div>
        </div>
      </section>

      <section className="px-6 py-20 md:px-12 md:py-28" id="decision-support">
        <div className="mx-auto grid max-w-7xl gap-14 lg:grid-cols-[1fr_.9fr] lg:items-center">
          <div><SectionLabel>Decision support</SectionLabel><h2 className="mt-4 max-w-xl font-display text-4xl leading-tight text-[#050807] md:text-5xl">Before you make a financial decision, understand what it changes.</h2>
            <p className="mt-6 max-w-xl text-base leading-8 text-[#737973]">Explore how changes in income and commitments could affect your plans before you decide.</p>
            <p className="mt-5 font-medium text-[#003d35]">Explore the possibilities before making the decision.</p>
          </div>
          <div className="border border-[#dcded8] bg-white p-6 md:p-8"><div className="flex items-center justify-between"><SectionLabel>Illustrative scenario</SectionLabel><span className="text-xs text-[#b28c4b]">What if?</span></div>
            <h3 className="mt-6 font-display text-3xl text-[#050807]">What if your income drops by 20%?</h3>
            <div className="mt-6 grid grid-cols-2 gap-3"><article className="bg-[#f7f6f2] p-4"><small className="text-[#737973]">Current monthly income</small><strong className="mt-2 block text-2xl">₦2.0M</strong></article><article className="bg-[#f7f6f2] p-4"><small className="text-[#737973]">Projected monthly income</small><strong className="mt-2 block text-2xl">₦1.6M</strong></article></div>
            <div className="mt-6 space-y-4 border-t border-[#e2e3de] pt-5 text-sm">{[["Safe to Spend","Recalculated"],["Emergency fund","Protection priorities maintained in the scenario"],["Financial goals","Timeline may need adjustment"],["Surplus","Reassessed against new income"]].map(([label,value]) => <div key={label} className="flex items-start justify-between gap-4"><span className="text-[#737973]">{label}</span><span className="max-w-[60%] text-right text-[#050807]">{value}</span></div>)}</div>
          </div>
        </div>
        <div className="mx-auto mt-10 max-w-7xl"><PrimaryLink>Explore the foundation</PrimaryLink></div>
      </section>

      <section className="ipile-marketing-cta">
        <div className="ipile-marketing-cta-inner">
          <p className="ipile-marketing-kicker">Your next chapter starts with clarity</p>
          <h2>A better understanding of your money starts here.</h2>
          <div className="ipile-marketing-cta-actions"><PrimaryLink>Build your financial foundation</PrimaryLink><Link href="#how-it-works" className="ipile-marketing-cta-secondary">See how IPÌLẸ̀ works <ArrowUpRight size={15} aria-hidden="true" /></Link></div>
          <p className="ipile-marketing-cta-brandline">Your money. In harmony.</p>
        </div>
      </section>
      <footer className="ipile-marketing-footer">
        <div><Wordmark size="sm" tone="light" /><small>Clarity for today. Confidence for tomorrow.</small></div>
        <nav><a href="#foundation">Platform</a><a href="#who-its-for">Who it is for</a><a href="#family">Shared finances</a><a href="#preview">Product preview</a><Link href="/login">Sign in</Link><Link href="/get-started">Get started</Link></nav>
        <small>© 2026 IPÌLẸ̀. All rights reserved.</small>
      </footer>
    </main>
  );
}
