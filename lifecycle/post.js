const fs = require('node:fs');
const path = require('node:path');
const root = process.env.STATE_profile_dir;
if (root) {
  const base = fs.realpathSync(process.env.RUNNER_TEMP);
  if (path.dirname(root) !== base || !/^terraform-aws-[A-Za-z0-9]+$/.test(path.basename(root))) throw new Error('Invalid lifecycle directory');
  fs.rmSync(root, { recursive: true, force: true });
}
