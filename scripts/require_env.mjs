export function requireEnv(name, env = process.env) {
  const value = env[name]?.trim();

  if (!value) {
    throw new Error(`${name} is required. Set it in the local environment before running this script.`);
  }

  return value;
}

