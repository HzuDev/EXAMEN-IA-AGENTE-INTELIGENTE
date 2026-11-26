;; Caso 2: estado tras reprobar el examen de la autoescuela.
;; Ya tiene CI, antecedentes y certificado medico; falta cert-conduccion.
;; El plan NO debe repetir tramites ya logrados.
(define (problem caso2-replanificacion)
  (:domain segip-licencia-p)
  (:init (mayor-18) (ci-vigente) (cert-antecedentes) (cert-medico))
  (:goal (licencia-emitida)))
