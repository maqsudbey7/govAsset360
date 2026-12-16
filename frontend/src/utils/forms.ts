import { z } from 'zod';

// Messages are translation keys under `errors.*`; <Field> translates them.
export const required = z.string().trim().min(1, 'required');
export const name = z.string().trim().min(2, 'required').max(200);
export const code = z.string().trim().min(1, 'required').max(40).regex(/^[A-Za-z0-9_\-./]+$/, 'codeFormat');
export const email = z.string().trim().pipe(z.email('email'));
export const newPassword = z.string().max(128).refine((v) => v.length >= 12 && /\p{L}/u.test(v) && /\d/.test(v), 'passwordPolicy');

export const orNull = (value: string) => value.trim() || null;
