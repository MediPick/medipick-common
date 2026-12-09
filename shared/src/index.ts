/**
 * @medipick/shared — plain TypeScript shared by the customer app (Expo), the pharmacy UI
 * (Next.js) and the admin web. No React, no DOM access at module load, no platform APIs.
 */
export * from './contracts/types';
export * from './api';
export * from './realtime';
export * from './polling';
export * from './visibility';
export * from './utils';
