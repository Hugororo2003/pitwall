import './landing.css';
import { runIntro } from './landing/intro';
import { initHero } from './landing/hero-tower';
import { initProgress } from './landing/progress';
import { initNavSpy } from './landing/nav';
import { initStory } from './landing/story';
import { initStats } from './landing/stats';
import { initCards } from './landing/cards';
import { initPipeline } from './landing/pipeline';
import { initCopy } from './landing/copy';

const version = document.getElementById('app-version');
if (version) version.textContent = `v${__APP_VERSION__}`;

const raceStart = runIntro();
initProgress();
initNavSpy();
initPipeline();
initCopy();
void initHero(raceStart);
void initStory();
void initStats();
void initCards();
