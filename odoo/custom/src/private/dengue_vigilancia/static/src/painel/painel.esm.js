import {Component, onWillStart, useState} from "@odoo/owl";

import {registry} from "@web/core/registry";
import {useService} from "@web/core/utils/hooks";
import {standardActionServiceProps} from "@web/webclient/actions/action_service";

export class DenguePainel extends Component {
    static template = "dengue_vigilancia.Painel";
    static props = {...standardActionServiceProps};

    setup() {
        this.orm = useService("orm");
        this.abas = [
            {id: "serie_semanal", nome: "Série semanal"},
            {id: "mapa", nome: "Mapa municipal"},
            {id: "piramide", nome: "Pirâmide etária"},
            {id: "alertas", nome: "Alertas"},
        ];
        this.state = useState({
            aba: "serie_semanal",
            ano: false,
            local: "CO",
            indicador: "incidencia",
            anos: [],
            locais: [],
            indicadores: [],
        });
        onWillStart(async () => {
            const opcoes = await this.orm.call("dengue.painel", "opcoes", []);
            Object.assign(this.state, opcoes);
            this.state.ano = opcoes.anos[0] || false;
        });
    }

    get parametros() {
        const {ano, local, indicador} = this.state;
        return new URLSearchParams({ano, local, indicador}).toString();
    }

    get urlPainel() {
        return `/dengue_vigilancia/painel/${this.state.aba}?${this.parametros}`;
    }

    get urlGeojson() {
        return `/dengue_vigilancia/geojson?${this.parametros}`;
    }
}

registry.category("actions").add("dengue_vigilancia.painel", DenguePainel);
