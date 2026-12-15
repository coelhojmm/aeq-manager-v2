import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { vi } from 'vitest'
import { Login } from './Login'

afterEach(() => vi.restoreAllMocks())

test('erro de credenciais mostra a mensagem do servidor e não entra', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(
    new Response(JSON.stringify({ detail: 'Utilizador ou palavra-passe inválidos' }), { status: 401 }))
  const onLogin = vi.fn()
  render(<Login onLogin={onLogin} />)
  fireEvent.change(screen.getByLabelText('Utilizador'), { target: { value: 'ana' } })
  fireEvent.change(screen.getByLabelText('Palavra-passe'), { target: { value: 'errada' } })
  fireEvent.click(screen.getByRole('button', { name: 'Entrar' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('inválidos')
  expect(onLogin).not.toHaveBeenCalled()
})

test('login correcto devolve o utilizador', async () => {
  const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(
    new Response(JSON.stringify({ utilizador: 'ana', nome: 'Ana', perfil: 'tecnico' }), { status: 200 }))
  const onLogin = vi.fn()
  render(<Login onLogin={onLogin} />)
  fireEvent.change(screen.getByLabelText('Utilizador'), { target: { value: 'ana' } })
  fireEvent.change(screen.getByLabelText('Palavra-passe'), { target: { value: 'uma frase longa qualquer' } })
  fireEvent.click(screen.getByRole('button', { name: 'Entrar' }))
  await waitFor(() => expect(onLogin).toHaveBeenCalledWith({ utilizador: 'ana', nome: 'Ana', perfil: 'tecnico' }))
  expect(fetchMock.mock.calls[0][0]).toBe('/api/sessao')
})
