import { useForm } from 'react-hook-form';
import { Alert, Field, FormActions } from './ui';

export interface FieldSpec {
  name: string;
  label: string;
  type?: 'text' | 'number' | 'date' | 'select' | 'textarea' | 'checkbox';
  options?: { value: string; label: string }[];
  required?: boolean;
  wide?: boolean;
}

export type FormValues = Record<string, string | boolean>;

/** Declarative form for simple records; the server remains the authority on validation. */
export function AutoForm({ fields, initial, busy, error, submit, onSubmit, onCancel }: {
  fields: FieldSpec[];
  initial?: FormValues;
  busy: boolean;
  error: unknown;
  submit?: string;
  onSubmit: (values: FormValues) => void;
  onCancel: () => void;
}) {
  const { register, handleSubmit, formState: { errors } } = useForm<FormValues>({ defaultValues: initial, shouldUnregister: true });
  return (
    <form noValidate className="space-y-4" onSubmit={handleSubmit(onSubmit)}>
      <Alert error={error} />
      <div className="grid gap-4 sm:grid-cols-2">
        {fields.map((f) => {
          const props = { ...register(f.name, f.required ? { required: 'required' } : undefined), className: 'input' };
          const message = errors[f.name]?.message as string | undefined;
          if (f.type === 'checkbox') return <label key={f.name} className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" {...register(f.name)} />{f.label}</label>;
          return (
            <div key={f.name} className={f.wide ? 'sm:col-span-2' : ''}>
              <Field label={f.required ? `${f.label} *` : f.label} error={message}>
                {f.type === 'select' ? (
                  <select {...props}><option value="">—</option>{f.options?.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}</select>
                ) : f.type === 'textarea' ? <textarea rows={3} {...props} /> : <input type={f.type ?? 'text'} step={f.type === 'number' ? 'any' : undefined} {...props} />}
              </Field>
            </div>
          );
        })}
      </div>
      <FormActions onCancel={onCancel} busy={busy} submit={submit} />
    </form>
  );
}

/** Empty strings become null, so optional fields can be cleared. */
export const nullable = (values: FormValues) =>
  Object.fromEntries(Object.entries(values).map(([k, v]) => [k, typeof v === 'string' ? v.trim() || null : v]));
