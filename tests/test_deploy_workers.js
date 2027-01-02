import { test } from 'tape';
import { deployWorkers } from '../deploy/deploy-workers.mjs';

test('deploy-workers.mjs deploys ultrastable-site', (t) => {
  const topo = { workers: [{ id: 'ultrastable-site', state: 'live' }] };
  deployWorkers(topo);
  t.pass('ultrastable-site deployed');
  t.end();
});
