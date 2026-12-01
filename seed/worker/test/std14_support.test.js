// SPDX-License-Identifier: LicenseRef-Ultrastable-USL-1.0
// Copyright (c) Ultrastable
// STD-REGISTER-READ-1: the register is read, never rewritten. The earlier file here used require() in an ES module (red on main for every pull request)
// and wrote seed/standards/standards.json from inside a test, looking for an STD-14 entry the register does not hold.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const reg = JSON.parse(readFileSync(new URL('../../standards/standards.json', import.meta.url), 'utf8'));

test('the standards register has unique ids, each with a status and a support value', () => {
  const ids = reg.entries.map(e => e.id);
  assert.equal(new Set(ids).size, ids.length, 'duplicate standard id');
  for (const e of reg.entries) {
    assert.ok(e.id && typeof e.status === 'string' && e.status, `${e.id}: no status`);
    assert.ok('support' in e, `${e.id}: no support field`);
  }
});
