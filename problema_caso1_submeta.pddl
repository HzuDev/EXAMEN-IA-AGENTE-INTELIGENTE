;; Caso 1: mayor de 18 con CI vencido -> el plan debe empezar por renovar-ci
(define (problem caso1-submeta-automatica)
  (:domain segip-licencia-p)
  (:init (mayor-18))
  (:goal (licencia-emitida)))
