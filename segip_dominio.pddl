;; Dominio STRIPS: primera licencia de conducir categoria P (SEGIP-SEGELIC, Bolivia)
;; Todos los predicados son proposicionales (aridad 0): el agente modela a UN solicitante.
;; Supuesto de mundo cerrado: lo que no esta en el estado se considera falso.
(define (domain segip-licencia-p)
  (:requirements :strips)
  (:predicates
    (mayor-18)
    (ci-vigente)
    (pago-antecedentes)
    (cert-antecedentes)
    (cert-medico)
    (cert-conduccion)
    (pago-segip)
    (licencia-emitida))

  (:action renovar-ci
    :parameters ()
    :precondition (and)
    :effect (ci-vigente))

  (:action pagar-antecedentes
    :parameters ()
    :precondition (ci-vigente)
    :effect (pago-antecedentes))

  (:action obtener-antecedentes
    :parameters ()
    :precondition (and (ci-vigente) (pago-antecedentes))
    :effect (and (cert-antecedentes) (not (pago-antecedentes))))

  (:action realizar-examen-medico
    :parameters ()
    :precondition (ci-vigente)
    :effect (cert-medico))

  (:action rendir-examen-autoescuela
    :parameters ()
    :precondition (and (mayor-18) (ci-vigente))
    :effect (cert-conduccion))

  (:action pagar-valorado-segip
    :parameters ()
    :precondition (ci-vigente)
    :effect (pago-segip))

  (:action tramitar-en-segip
    :parameters ()
    :precondition (and (mayor-18) (ci-vigente) (cert-antecedentes) (cert-medico)
                       (cert-conduccion) (pago-segip))
    :effect (and (licencia-emitida) (not (pago-segip)))))
