import { api } from '../lib/api';
import type { TokenPair, User } from '../types/api';

export async function register(
  email: string,
  password: string,
  fullName: string,
): Promise<User> {
  return api.postAuth<User>('/api/v1/auth/register', {
    email,
    password,
    full_name: fullName,
  });
}

export async function login(email: string, password: string): Promise<TokenPair> {
  return api.postAuth<TokenPair>('/api/v1/auth/login', { email, password });
}

export async function fetchMe(): Promise<User> {
  return api.get<User>('/api/v1/auth/me');
}

/**
 * Best-effort server-side revocation. Callers must still clear local
 * tokens — the session is dead even if the network call fails.
 */
export async function revokeRefreshToken(refreshToken: string): Promise<void> {
  await api.postAuth<void>('/api/v1/auth/logout', {
    refresh_token: refreshToken,
  });
}