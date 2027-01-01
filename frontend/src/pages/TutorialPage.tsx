import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ClipboardList,
  FileCheck2,
  GitPullRequest,
  GraduationCap,
  History,
  LayoutDashboard,
  Split,
} from 'lucide-react';
import { TUTORIAL_PAGES } from '../data/tutorialChapters';
import type { TutorialPageId } from '../data/tutorialChapters';
import { RequirementStateBadge } from '../components/StatusBadges';
import type { RequirementState } from '../types/briefready';

const PAGE_ICONS = {
  dashboard: LayoutDashboard,
  requirements: ClipboardList,
  'two-readings': Split,
  'changes-diff': GitPullRequest,
  'decision-replay': History,
  'approved-brief': FileCheck2,
};

const PAGE_TILE_STYLES: Record<TutorialPageId, string> = {
  dashboard: 'bg-blue-50 text-blue-700',
  requirements: 'bg-teal-50 text-teal-700',
  'two-readings': 'bg-violet-50 text-violet-700',
  'changes-diff': 'bg-amber-50 text-amber-700',
  'decision-replay': 'bg-emerald-50 text-emerald-700',
  'approved-brief': 'bg-sky-50 text-sky-700',
};

const REQUIREMENT_STATES: RequirementState[] = ['Confirmed', 'Unclear', 'Missing', 'Conflict'];

export const TutorialPage: React.FC = () => {
  const [selectedId, setSelectedId] = useState<TutorialPageId | null>(null);
  const selectedPage = TUTORIAL_PAGES.find((page) => page.id === selectedId) ?? null;
  const selectedIndex = selectedPage
    ? TUTORIAL_PAGES.findIndex((page) => page.id === selectedPage.id)
    : -1;

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-blue-50 text-blue-700">
            <GraduationCap className="h-4 w-4" aria-hidden="true" />
          </span>
          <div>
            <h1 className="text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
              BriefReady Tutorial
            </h1>
            <p className="text-xs text-slate-500">
              Learn the six main pages of the BriefReady workflow.
            </p>
          </div>
        </div>
        <span className="rounded-full border border-slate-200 bg-white px-3 py-1 text-[11px] font-semibold text-slate-600 shadow-sm">
          6 workflow pages
        </span>
      </div>

      {selectedPage ? (
        <section className="mx-auto max-w-3xl space-y-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-7">
          <div className="flex items-center justify-between gap-3">
            <button
              type="button"
              onClick={() => setSelectedId(null)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition-colors hover:border-slate-400 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2"
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Back to all pages</span>
            </button>
            <span className="font-mono text-[11px] font-semibold text-slate-400">
              {selectedIndex + 1} / {TUTORIAL_PAGES.length}
            </span>
          </div>

          <div className="flex items-start gap-3.5">
            <span
              className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${PAGE_TILE_STYLES[selectedPage.id]}`}
            >
              {React.createElement(PAGE_ICONS[selectedPage.id], {
                className: 'h-5 w-5',
                'aria-hidden': true,
              })}
            </span>
            <div className="min-w-0">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Page guide
              </div>
              <h2 className="text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
                {selectedPage.pageName}
              </h2>
              <p className="mt-1 text-sm leading-relaxed text-slate-600">
                {selectedPage.overview}
              </p>
            </div>
          </div>

          {selectedPage.stateLegend && (
            <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Requirement states
              </div>
              <div className="mt-2 flex flex-wrap gap-2">
                {REQUIREMENT_STATES.map((state) => (
                  <RequirementStateBadge key={state} state={state} />
                ))}
              </div>
            </div>
          )}

          <div>
            <h3 className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              What you can do here
            </h3>
            <ul className="mt-2 space-y-2">
              {selectedPage.points.map((point) => (
                <li
                  key={point}
                  className="flex items-start gap-2.5 rounded-lg border border-slate-200 bg-slate-50/60 px-3 py-2.5"
                >
                  <CheckCircle2
                    className="mt-0.5 h-4 w-4 shrink-0 text-blue-600"
                    aria-hidden="true"
                  />
                  <span className="text-sm leading-relaxed text-slate-700">{point}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="flex items-start gap-3 rounded-xl border border-blue-200 bg-blue-50/60 p-4">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-blue-200 bg-white text-blue-700">
              <BookOpen className="h-4 w-4" aria-hidden="true" />
            </span>
            <div className="min-w-0">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-blue-800">
                Example
              </div>
              <div className="mt-0.5 text-sm font-semibold text-slate-900">
                {selectedPage.example.title}
              </div>
              <p className="mt-0.5 text-sm leading-relaxed text-slate-700">
                {selectedPage.example.body}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
            <span className="text-xs font-semibold text-slate-500">Open in BriefReady:</span>
            {selectedPage.links.map((link, index) => (
              <Link
                key={link.to}
                to={link.to}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2 ${
                  index === 0
                    ? 'bg-blue-600 text-white shadow-sm hover:bg-blue-700'
                    : 'border border-slate-300 bg-white text-slate-700 hover:border-slate-400 hover:bg-slate-50'
                }`}
              >
                <span>{link.label}</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            ))}
          </div>
        </section>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {TUTORIAL_PAGES.map((page, index) => {
            const Icon = PAGE_ICONS[page.id];
            return (
              <article
                key={page.id}
                onClick={() => setSelectedId(page.id)}
                className="group flex cursor-pointer flex-col rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition-all hover:-translate-y-0.5 hover:border-blue-300 hover:shadow-md"
              >
                <div className="flex items-start justify-between gap-2">
                  <span
                    className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${PAGE_TILE_STYLES[page.id]}`}
                  >
                    <Icon className="h-5 w-5" aria-hidden="true" />
                  </span>
                  <span className="font-mono text-[11px] font-semibold text-slate-300">
                    {String(index + 1).padStart(2, '0')}
                  </span>
                </div>
                <h2 className="mt-3.5 text-base font-semibold text-slate-900">
                  {page.pageName}
                </h2>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-600">
                  {page.description}
                </p>
                <div className="mt-auto pt-4">
                  <button
                    type="button"
                    aria-label={`Explore ${page.pageName}`}
                    onClick={(event) => {
                      event.stopPropagation();
                      setSelectedId(page.id);
                    }}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-700 transition-colors group-hover:bg-blue-600 group-hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2"
                  >
                    <span>Explore</span>
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
};
