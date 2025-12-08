# Arquivo: app.py

# ----------------------------------------------------
# 1. IMPORTS E CONFIGURAÇÃO INICIAL
# ----------------------------------------------------
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash 
from datetime import datetime, date
from calendar import monthrange 
from flask_login import UserMixin, LoginManager, login_user, login_required, logout_user, current_user 
from sqlalchemy import or_, func

app = Flask(__name__)
# Chave Secreta MUITO IMPORTANTE para sessões e Flask-Login
app.config['SECRET_KEY'] = 'uma_chave_secreta_muito_longa_e_aleatoria_para_indvidados' 
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///indvidados_FINAL.db' 
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app) 

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login' 

# ----------------------------------------------------
# FUNÇÕES E CONFIGURAÇÕES DE ESTILO
# ----------------------------------------------------
# Mapeamento de Cores para Estética dos Cartões (Ainda usado, mesmo no Dark Mode)
CARD_COLORS = {
    'nubank': {'border': '#820ad1', 'bg': '#2a1a36', 'text': '#d8a9f8'},
    'itau': {'border': '#ff6200', 'bg': '#482a0b', 'text': '#ffb078'},
    'mercado pago': {'border': '#009ee3', 'bg': '#123748', 'text': '#88d7ff'},
    'bradesco': {'border': '#e4002b', 'bg': '#4a171c', 'text': '#ff8686'},
    'c6 bank': {'border': '#363636', 'bg': '#363636', 'text': '#f0f0f0'},
    # Cor padrão para outros cartões (Ajustado para Dark Mode)
    'default': {'border': '#00bcd4', 'bg': '#1e3c42', 'text': '#a0e6ff'} 
}

def get_card_style(card_name):
    """Retorna as cores CSS para o cartão."""
    name_lower = card_name.lower().strip()
    return CARD_COLORS.get(name_lower, CARD_COLORS['default'])

@app.context_processor
def utility_processor():
    """Funções injetadas no template, incluindo o novo get_card_style."""
    def format_currency(value):
        if value is None:
            return "R$ 0,00"
        return f"R$ {float(value):,.2f}".replace('.', '#').replace(',', '.').replace('#', ',')
    
    def get_card_style_in_context(card_name):
        return get_card_style(card_name)

    return dict(format_currency=format_currency, get_card_style=get_card_style_in_context)

def calcular_total_cartao_mes(cartao_id, mes, ano):
    """Calcula o total gasto em um cartão específico para um ciclo de fatura."""
    
    cartao_obj = Cartao.query.get(cartao_id)
    if not cartao_obj:
        return 0.0

    dia_fechamento_cartao = cartao_obj.dia_fechamento

    data_fim_dia = dia_fechamento_cartao - 1
    mes_anterior = mes - 1 if mes > 1 else 12
    ano_anterior = ano if mes > 1 else ano - 1
        
    data_inicio_dia = dia_fechamento_cartao
    
    try:
         _, ultimo_dia_mes_anterior = monthrange(ano_anterior, mes_anterior)
         if data_inicio_dia > ultimo_dia_mes_anterior:
             data_inicio_dia = ultimo_dia_mes_anterior
             
         data_inicio_fatura = datetime(ano_anterior, mes_anterior, data_inicio_dia)
         data_fim_fatura = datetime(ano, mes, data_fim_dia, 23, 59, 59)
    except ValueError:
         data_inicio_fatura = datetime(ano, mes, 1)
         data_fim_fatura = datetime(ano, mes, monthrange(ano, mes)[1], 23, 59, 59)

    # Busca todos os gastos VINCULADOS a este cartão (compartilhado)
    todos_os_gastos = Gasto.query.filter(Gasto.cartao_id == cartao_id).all()
    
    total_gasto = 0.0
    
    for gasto in todos_os_gastos:
        purchase_date = gasto.data_compra
        
        # Lógica de Parcelamento
        installment_index = (ano - purchase_date.year) * 12 + \
                            (mes - purchase_date.month) + 1
        
        valor_parcela = float(gasto.valor) / gasto.total_parcelas if gasto.total_parcelas > 0 else float(gasto.valor)

        # Checa se esta parcela cai no ciclo de fatura
        if 1 <= installment_index <= gasto.total_parcelas:
            
            mes_parcela = purchase_date.month + installment_index - 1
            ano_parcela = purchase_date.year + (mes_parcela - 1) // 12
            mes_parcela = (mes_parcela - 1) % 12 + 1
            
            # Usando o 1º dia do mês da parcela para checar o ciclo de fatura
            virtual_date = datetime(ano_parcela, mes_parcela, 1)

            if data_inicio_fatura <= virtual_date <= data_fim_fatura:
                total_gasto += valor_parcela
                
    return total_gasto

# ----------------------------------------------------
# 2. MODELOS (TABELAS DO BANCO DE DADOS)
# ----------------------------------------------------
class Usuario(db.Model, UserMixin): 
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False) 

    cartoes = db.relationship('Cartao', backref='proprietario', lazy='dynamic')
    gastos = db.relationship('Gasto', backref='autor', lazy='dynamic')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Cartao(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    dia_fechamento = db.Column(db.Integer, default=25) 
    
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuario.id'), nullable=False) 

    gastos = db.relationship('Gasto', backref='cartao', lazy='dynamic')

class Gasto(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    descricao = db.Column(db.String(255), nullable=False)
    valor = db.Column(db.Numeric(10, 2), nullable=False) 
    data = db.Column(db.DateTime, default=datetime.utcnow, nullable=False) 
    
    data_compra = db.Column(db.Date, nullable=False)
    total_parcelas = db.Column(db.Integer, nullable=False, default=1)

    cartao_id = db.Column(db.Integer, db.ForeignKey('cartao.id'), nullable=False)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuario.id'), nullable=False) 

@login_manager.user_loader
def load_user(user_id):
    return Usuario.query.get(int(user_id)) 


# ----------------------------------------------------
# 3. ROTAS DE AUTENTICAÇÃO E GERENCIAMENTO
# ----------------------------------------------------
@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        name = request.form.get('name') 
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')

        if password != confirm_password:
            flash("As senhas não coincidem.", 'error')
            return redirect(url_for('register'))
        
        user_exists = Usuario.query.filter_by(email=email).first()
        if user_exists:
            flash(f"O e-mail {email} já está cadastrado.", 'error')
            return redirect(url_for('register'))
            
        new_user = Usuario(nome=name, email=email)
        new_user.set_password(password)

        try:
            db.session.add(new_user)
            db.session.commit()
            flash(f"Usuário {name} cadastrado com sucesso! Faça login.", 'success')
            return redirect(url_for('login'))
        except Exception as e:
            db.session.rollback()
            flash(f"Erro no banco de dados durante o cadastro.", 'error')
            return redirect(url_for('register'))

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        email = request.form.get('username')
        password = request.form.get('password')
        
        user = Usuario.query.filter_by(email=email).first() 

        if user and user.check_password(password):
            login_user(user) 
            return redirect(url_for('dashboard')) 
        else:
            flash("Falha no login: Usuário ou senha inválidos.", 'error')
            return redirect(url_for('login')) 

    return render_template('login.html')

@app.route('/logout')
@login_required 
def logout():
    logout_user() 
    return redirect(url_for('login'))

@app.route('/add_expense', methods=['POST'])
@login_required 
def add_expense():
    if request.method == 'POST':
        try:
            descricao = request.form.get('descricao')
            valor = request.form.get('valor')
            cartao_id = request.form.get('cartao_id')
            data_compra_str = request.form.get('data_compra')
            total_parcelas_str = request.form.get('total_parcelas', '1')
            
            if not cartao_id:
                flash("Nenhum cartão selecionado.", 'error')
                return redirect(url_for('dashboard', view='cadastro'))
            
            valor_float = float(valor.replace(',', '.')) 
            cartao_id_int = int(cartao_id)
            total_parcelas_int = int(total_parcelas_str)
            
            data_compra_date = datetime.strptime(data_compra_str, '%Y-%m-%d').date()
            
            novo_gasto = Gasto(
                descricao=descricao,
                valor=valor_float,
                cartao_id=cartao_id_int,
                usuario_id=current_user.id,
                data=datetime.utcnow(), 
                data_compra=data_compra_date, 
                total_parcelas=total_parcelas_int 
            )
            
            db.session.add(novo_gasto)
            db.session.commit()
            
            flash(f"Gasto '{descricao}' registrado com sucesso!", 'success')
            return redirect(url_for('dashboard', view='cadastro'))

        except Exception as e:
            print(f"Erro ao adicionar gasto: {e}")
            db.session.rollback() 
            flash("Erro ao adicionar gasto. Verifique os campos.", 'error')
            return redirect(url_for('dashboard', view='cadastro')) 

@app.route('/add_card', methods=['POST'])
@login_required 
def add_card():
    if request.method == 'POST':
        try:
            nome = request.form.get('card_name')
            dia_fechamento = request.form.get('closing_day', type=int)
            
            if not nome or not dia_fechamento:
                flash("Nome e dia de fechamento são obrigatórios.", 'error')
                return redirect(url_for('dashboard', view='add_card'))

            if dia_fechamento < 1 or dia_fechamento > 31:
                flash("Dia de fechamento inválido.", 'error')
                return redirect(url_for('dashboard', view='add_card'))

            novo_cartao = Cartao(
                nome=nome,
                dia_fechamento=dia_fechamento,
                usuario_id=current_user.id
            )
            
            db.session.add(novo_cartao)
            db.session.commit()
            
            flash(f"Novo cartão '{nome}' adicionado com sucesso!", 'success')
            return redirect(url_for('dashboard', view='add_card'))

        except Exception as e:
            db.session.rollback() 
            flash("Erro ao adicionar cartão. Tente novamente.", 'error')
            return redirect(url_for('dashboard', view='add_card')) 

@app.route('/delete_expense/<int:gasto_id>', methods=['POST'])
@login_required
def delete_expense(gasto_id):
    gasto_a_excluir = Gasto.query.filter_by(id=gasto_id, usuario_id=current_user.id).first() 

    if gasto_a_excluir:
        try:
            db.session.delete(gasto_a_excluir)
            db.session.commit()
            flash(f"Gasto ID {gasto_id} excluído com sucesso.", 'success')
            # Redireciona para o histórico com a visão atual
            return redirect(url_for('dashboard', view='historico', visao=request.args.get('visao', 'todos_meus')))
        except Exception as e:
            db.session.rollback()
            flash("Erro ao excluir gasto.", 'error')
            return redirect(url_for('dashboard', view='historico'))
    else:
        flash("Gasto não encontrado ou acesso negado.", 'error')
        return redirect(url_for('dashboard', view='historico'))

@app.route('/delete_card/<int:cartao_id>', methods=['POST'])
@login_required
def delete_card(cartao_id):
    cartao_a_excluir = Cartao.query.filter_by(id=cartao_id, usuario_id=current_user.id).first()

    if cartao_a_excluir:
        try:
            # Remover gastos associados ao cartão (para evitar erros de chave estrangeira)
            Gasto.query.filter_by(cartao_id=cartao_id, usuario_id=current_user.id).delete()
            
            db.session.delete(cartao_a_excluir)
            db.session.commit()
            
            flash(f"Cartão '{cartao_a_excluir.nome}' e todos os seus gastos foram excluídos com sucesso.", 'success')
            
        except Exception as e:
            db.session.rollback()
            flash(f"Erro ao excluir cartão: {e}", 'error')
    else:
        flash("Cartão não encontrado ou você não tem permissão para excluí-lo.", 'error')
        
    return redirect(url_for('dashboard', view='add_card'))


# ----------------------------------------------------
# 4. ROTA DO DASHBOARD (/dashboard) - COM VISÃO SALDO E CASAL
# ----------------------------------------------------
@app.route('/dashboard')
@login_required 
def dashboard():
    
    hoje = datetime.now()
    
    # --- 1. CONFIGURAÇÃO DE FILTROS (Mês/Ano/Cartão/VISÃO) ---
    cartao_selecionado_id = request.args.get('cartao', type=int)
    mes_selecionado = request.args.get('mes', type=int) or hoje.month
    ano_selecionado = request.args.get('ano', type=int) or hoje.year
    
    # visao_selecionada pode ser 'todos_meus' (padrão), 'casal', ou 'saldo'
    visao_selecionada = request.args.get('visao', 'todos_meus') 
    
    # view_mode agora padroniza para 'cadastro' se não for histórico ou add_card
    # O padrão é 'cadastro' por pedido do usuário
    view_mode = request.args.get('view', 'cadastro') 

    meses = {
        1: 'Janeiro', 2: 'Fevereiro', 3: 'Março', 4: 'Abril', 5: 'Maio', 6: 'Junho', 
        7: 'Julho', 8: 'Agosto', 9: 'Setembro', 10: 'Outubro', 11: 'Novembro', 12: 'Dezembro'
    }

    # Esta lista agora contém TODOS os cartões para o Jinja (para o Cadastro)
    cartoes_disponiveis = Cartao.query.all()
    
    # Prepara dados para os cards: usa TODOS os cartões se a visão for 'casal' ou 'saldo'
    cartoes_com_total = []
    if visao_selecionada in ['casal', 'saldo']:
        # Obtém todos os cartões cadastrados no sistema, independentemente do dono
        cartoes_para_cards = Cartao.query.all()
    else:
        # Apenas os cartões do usuário logado
        cartoes_para_cards = Cartao.query.filter_by(usuario_id=current_user.id).all()
    
    for cartao in cartoes_para_cards:
        total = calcular_total_cartao_mes(cartao.id, mes_selecionado, ano_selecionado)
        estilo = get_card_style(cartao.nome) 
        cartoes_com_total.append({
            'id': cartao.id,
            'nome': cartao.nome,
            'dia_fechamento': cartao.dia_fechamento,
            'total_gasto_mes': total,
            'proprietario_id': cartao.usuario_id, 
            'estilo_border': estilo['border'],
            'estilo_bg': estilo['bg'],
            'estilo_text': estilo['text']
        })

    # --- 2. DEFINIÇÃO DO PERÍODO DA FATURA (CICLO DE FECHAMENTO) ---
    data_inicio_fatura = None
    data_fim_fatura = None
    
    # Se view_mode for historico, calculamos as datas da fatura
    if view_mode == 'historico':
        if cartao_selecionado_id:
            # Se um cartão específico for selecionado, usa o ciclo de fatura dele
            cartao_obj_selecionado = Cartao.query.get(cartao_selecionado_id)
            if cartao_obj_selecionado:
                dia_fechamento_cartao = cartao_obj_selecionado.dia_fechamento
                
                data_fim_dia = dia_fechamento_cartao - 1
                mes_anterior = mes_selecionado - 1 if mes_selecionado > 1 else 12
                ano_anterior = ano_selecionado if mes_selecionado > 1 else ano_selecionado - 1
                data_inicio_dia = dia_fechamento_cartao
                
                try:
                    _, ultimo_dia_mes_anterior = monthrange(ano_anterior, mes_anterior)
                    if data_inicio_dia > ultimo_dia_mes_anterior:
                        data_inicio_dia = ultimo_dia_mes_anterior
                        
                    data_inicio_fatura = datetime(ano_anterior, mes_anterior, data_inicio_dia)
                    data_fim_fatura = datetime(ano_selecionado, mes_selecionado, data_fim_dia, 23, 59, 59)
                except ValueError:
                    # Em caso de erro, usa o mês civil
                    data_inicio_fatura = datetime(ano_selecionado, mes_selecionado, 1)
                    data_fim_fatura = datetime(ano_selecionado, mes_selecionado, monthrange(ano_selecionado, mes_selecionado)[1], 23, 59, 59)
        else: 
            # Visão "TODOS" usa o Mês Civil
            data_inicio_fatura = datetime(ano_selecionado, mes_selecionado, 1)
            data_fim_fatura = datetime(ano_selecionado, mes_selecionado, monthrange(ano_selecionado, mes_selecionado)[1], 23, 59, 59)
    
    # Se não estiver no modo histórico, usa o mês civil como padrão
    if data_inicio_fatura is None:
        data_inicio_fatura = datetime(ano_selecionado, mes_selecionado, 1)
        data_fim_fatura = datetime(ano_selecionado, mes_selecionado, monthrange(ano_selecionado, mes_selecionado)[1], 23, 59, 59)

    # --- 3. LÓGICA DE FILTRAGEM (HISTÓRICO e CÁLCULO DE SALDO) ---
    
    gastos_filtrados = []
    total_gasto_consolidado = 0
    query = Gasto.query
    
    # 3.1. Filtro de Gastos base
    if visao_selecionada in ['saldo', 'casal']:
        # Para o saldo e casal, precisamos de TODOS os gastos de TODOS os cartões
        todos_cartoes_ids = [c.id for c in Cartao.query.all()]
        if todos_cartoes_ids:
            query = query.filter(Gasto.cartao_id.in_(todos_cartoes_ids))
        else:
             query = query.filter(Gasto.id == None) 
    elif cartao_selecionado_id:
        # Filtro por Cartão Específico (que pertence ao usuário logado ou não, dependendo da necessidade)
        query = query.filter(Gasto.cartao_id == cartao_selecionado_id)
        
    else: # visao_selecionada == 'todos_meus' (Visão Padrão)
        # Visão Individual (Todos os Meus Cartões)
        cartao_ids_do_usuario_logado = [c.id for c in Cartao.query.filter_by(usuario_id=current_user.id).all()]
        
        if cartao_ids_do_usuario_logado:
            query = query.filter(Gasto.cartao_id.in_(cartao_ids_do_usuario_logado))
        else:
             query = query.filter(Gasto.id == None) 
        
    todos_os_gastos = query.all()

    # 3.2. Lógica de Parcelamento e Acumulação (Histórico e Saldo)
    
    # Inicializa variáveis para o cálculo do Saldo Devedor
    pago_total_paulo = 0.0 
    pago_total_isa = 0.0   
    
    # Assumindo que o sistema tem apenas Paulo e Isa para o cálculo do Saldo
    paulo = Usuario.query.filter_by(nome='Paulo').first()
    isa = Usuario.query.filter_by(nome='Isa').first()
    
    if paulo and isa:
        paulo_cartoes_ids = [c.id for c in Cartao.query.filter_by(usuario_id=paulo.id).all()]
        isa_cartoes_ids = [c.id for c in Cartao.query.filter_by(usuario_id=isa.id).all()]

    for gasto in todos_os_gastos:
        purchase_date = gasto.data_compra
        
        installment_index = (ano_selecionado - purchase_date.year) * 12 + \
                            (mes_selecionado - purchase_date.month) + 1
        
        valor_parcela = float(gasto.valor) / gasto.total_parcelas if gasto.total_parcelas > 0 else float(gasto.valor)

        if 1 <= installment_index <= gasto.total_parcelas:
            
            mes_parcela = purchase_date.month + installment_index - 1
            ano_parcela = purchase_date.year + (mes_parcela - 1) // 12
            mes_parcela = (mes_parcela - 1) % 12 + 1
            
            virtual_date = datetime(ano_parcela, mes_parcela, 1)

            if data_inicio_fatura <= virtual_date <= data_fim_fatura:
                
                # Acumulação do Gasto Consolidado para o Histórico
                total_gasto_consolidado += valor_parcela
                
                # --- LÓGICA DE SALDO DEVEDOR ---
                if paulo and isa:
                    # Acumula o Pago Individual (Quem fez o pagamento/de qual cartão saiu)
                    if gasto.cartao_id in paulo_cartoes_ids:
                        pago_total_paulo += valor_parcela
                    elif gasto.cartao_id in isa_cartoes_ids:
                        pago_total_isa += valor_parcela
                # Fim Lógica de Saldo Devedor
                
                # Preenche a lista para o Histórico (se não for a visão 'saldo')
                if view_mode == 'historico' and visao_selecionada != 'saldo':
                    parcelas_restantes = gasto.total_parcelas - installment_index
                    gastos_filtrados.append({
                        'id': gasto.id,
                        'descricao': gasto.descricao,
                        'valor': valor_parcela, 
                        'cartao': Cartao.query.get(gasto.cartao_id), 
                        'autor': Usuario.query.get(gasto.usuario_id),
                        'data': virtual_date, 
                        'data_compra': purchase_date.strftime('%d/%m/%Y'),
                        'parcelamento_info': f"{installment_index}/{gasto.total_parcelas}",
                        'parcelas_restantes': parcelas_restantes,
                        'valor_total_compra': float(gasto.valor),
                        'total_parcelas': gasto.total_parcelas 
                    })
                
    if view_mode == 'historico' and visao_selecionada != 'saldo':
        gastos_filtrados.sort(key=lambda x: x['data'], reverse=True)
        total_gasto = total_gasto_consolidado
    else:
        total_gasto = total_gasto_consolidado # Mantém o total para o card principal
        

    # --- 3.3. CÁLCULO FINAL DO SALDO DEVEDOR ---
    saldo_devedor_final = None
    if visao_selecionada == 'saldo' and paulo and isa:
        total_gasto_comum = pago_total_paulo + pago_total_isa
        
        # O total que cada um deve contribuir (divisão por 2)
        devido_individual = total_gasto_comum / 2.0 if total_gasto_comum > 0 else 0.0
        
        # O saldo que Paulo deve receber (se positivo) ou pagar (se negativo)
        saldo_paulo = pago_total_paulo - devido_individual
        
        # O saldo que Isa deve receber (se positivo) ou pagar (se negativo)
        saldo_isa = pago_total_isa - devido_individual
        
        saldo_devedor_final = {
            'total_comum': total_gasto_comum,
            'devido_individual': devido_individual,
            'pago_paulo': pago_total_paulo,
            'pago_isa': pago_total_isa,
            'saldo_paulo': saldo_paulo,
            'saldo_isa': saldo_isa,
            'paulo': paulo,
            'isa': isa
        }
        
    # --- 4. RENDERIZAÇÃO ---
    
    return render_template(
        'dashboard.html', 
        cartoes=cartoes_com_total, 
        gastos=gastos_filtrados,
        usuario_logado=current_user,
        total_gasto=total_gasto,
        mes_selecionado=mes_selecionado,
        ano_selecionado=ano_selecionado,
        cartao_selecionado_id=cartao_selecionado_id,
        data_inicio_fatura=data_inicio_fatura.strftime('%d/%m/%Y'),
        data_fim_fatura=data_fim_fatura.strftime('%d/%m/%Y'),
        view_mode=view_mode,
        now=datetime.now(),
        meses=meses,
        visao_selecionada=visao_selecionada,
        saldo_devedor=saldo_devedor_final,
        cartoes_disponiveis=cartoes_disponiveis # Passando TODOS os cartões para o cadastro compartilhado
    )

# ----------------------------------------------------
# 5. ROTAS AUXILIARES E INICIALIZAÇÃO
# ----------------------------------------------------
@app.route('/')
def index():
    return redirect(url_for('login'))

if __name__ == '__main__':
    with app.app_context():
        
        db.create_all()
        print("--- BANCO DE DADOS 'indvidados_FINAL.db' CRIADO/VALIDADO. ---")

        if Usuario.query.count() == 0:
            print("--- CRIANDO USUÁRIOS E DADOS DE TESTE ---")
            user1 = Usuario(nome='Paulo', email='paulo@email.com')
            user1.set_password('123456') 
            user2 = Usuario(nome='Isa', email='isa@email.com') 
            user2.set_password('123456')
            db.session.add_all([user1, user2])
            db.session.commit()
            
            u1_id = Usuario.query.filter_by(email='paulo@email.com').first().id
            u2_id = Usuario.query.filter_by(email='isa@email.com').first().id

            cartao1 = Cartao(nome='Nubank', dia_fechamento=20, usuario_id=u1_id) # Cartão do Paulo
            cartao2 = Cartao(nome='Itau', dia_fechamento=15, usuario_id=u1_id)   # Cartão do Paulo
            cartao3 = Cartao(nome='Mercado Pago', dia_fechamento=28, usuario_id=u2_id) # Cartão da Isa

            db.session.add_all([cartao1, cartao2, cartao3])
            db.session.commit()

            c1_id = Cartao.query.filter_by(nome='Nubank').first().id
            c3_id = Cartao.query.filter_by(nome='Mercado Pago').first().id
            
            # Gasto Parcelado do Paulo no Nubank: 5 x R$ 100.00. (1ª parcela em Dez/2025)
            gasto_teste = Gasto(
                descricao='Fone de Ouvido (5x)',
                valor=500.00,
                data_compra=date(2025, 11, 25), 
                total_parcelas=5,
                cartao_id=c1_id,
                usuario_id=u1_id
            )
            # Gasto à vista da Isa no cartão do Paulo (Nubank). (Cai em Dez/2025)
            gasto_teste2 = Gasto(
                descricao='Jantar (Isa no Nubank)',
                valor=120.00,
                data_compra=date(2025, 11, 28),
                total_parcelas=1,
                cartao_id=c1_id,
                usuario_id=u2_id 
            )
            # Gasto do Paulo à vista no cartão dele (Nubank). (Cai em Dez/2025)
            gasto_teste3 = Gasto(
                descricao='Gasolina (Paulo no Nubank)',
                valor=80.00,
                data_compra=date(2025, 12, 5),
                total_parcelas=1,
                cartao_id=c1_id,
                usuario_id=u1_id
            )
            # Gasto da Isa no Cartão dela (Mercado Pago).
            gasto_teste4 = Gasto(
                descricao='Sapato (Isa no MP)',
                valor=250.00,
                data_compra=date(2025, 12, 2),
                total_parcelas=1,
                cartao_id=c3_id,
                usuario_id=u2_id
            )
            
            db.session.add_all([gasto_teste, gasto_teste2, gasto_teste3, gasto_teste4])
            db.session.commit()
            print("--- DADOS INICIAIS INSERIDOS ---")
        else:
            print("Usuários de teste já existem. Pulando criação.")


    app.run(debug=True)