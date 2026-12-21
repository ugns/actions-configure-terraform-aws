const fs = require('node:fs');
const path = require('node:path');
if (process.env.TERRAFORM_AWS_PROFILE_DIR) throw new Error('Only one invocation per job is supported');
const base = fs.realpathSync(process.env.RUNNER_TEMP);
if (/[\r\n]/.test(base)) throw new Error('Invalid runner temporary path');
const root = fs.mkdtempSync(path.join(base, 'terraform-aws-'));
try {
  fs.chmodSync(root, 0o700);
  fs.appendFileSync(process.env.GITHUB_STATE, 'profile_dir=' + root + '\n');
  fs.appendFileSync(process.env.GITHUB_ENV, 'TERRAFORM_AWS_PROFILE_DIR=' + root + '\n');
} catch (error) {
  fs.rmSync(root, { recursive: true, force: true });
  throw error;
}
